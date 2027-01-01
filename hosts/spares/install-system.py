"""Signed, off-host NUC deployments under nixos-deploy.lock."""

import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

STATE = Path('/var/lib/nuc-home-install')
CURRENT = Path('/run/current-system')
PROFILE = Path('/nix/var/nix/profiles/system')
HA = 'home-assistant.service'
PROBE = Path('/.lab-reset-probe')
CHECKS = Path('/run/lab-preflight')


def require(ok, reason):
    if not ok:
        raise SystemExit(reason)


def output(*args):
    return subprocess.check_output(args, stdin=subprocess.DEVNULL, text=True).strip()


def github(path):
    return json.loads(output('curl', '-qfsS', '--max-time', '15', '-H', 'Cache-Control: no-cache',
                             'https://api.github.com/repos/edmundmiller/dotfiles/' + path))


def admit(m, *, home=False):
    sha = m['sha']
    require(re.fullmatch('[0-9a-f]{40}', sha) and 0 <= time.time() - m['issued'] <= 1200, 'Invalid or expired authorization')
    run = github('actions/runs/' + m['run'])
    require(run['path'] == '.github/workflows/deploy-nuc.yml' and run['event'] == 'workflow_dispatch'
            and run['head_branch'] == 'main' and run['head_sha'] == sha and run['run_attempt'] == 1
            and run['status'] == 'in_progress' and run['actor']['login'] == run['triggering_actor']['login'] == 'edmundmiller',
            'Not a live owner dispatch')
    ci = github(f'actions/workflows/ci.yml/runs?branch=main&event=push&head_sha={sha}&per_page=1')['workflow_runs'][0]
    require(ci['path'] == '.github/workflows/ci.yml' and ci['event'] == 'push' and ci['head_branch'] == 'main'
            and ci['head_sha'] == sha and ci['status'] == 'completed' and ci['conclusion'] == 'success'
            and [ci['id'], ci['run_attempt']] == m['ci'], 'CI changed or not green')
    # The protected builder signs the exact tip it evaluated against the built
    # Home derivation. Never extend that proof to a later tip, Lab or rollback.
    tip = m.get('equivalentMain', sha)
    if tip != sha:
        require(home and m['operation'] == 'system' and re.fullmatch('[0-9a-f]{40}', tip), 'Invalid Home comparison')
        comparison = github(f'compare/{sha}...{tip}?per_page=1')
        require(comparison['status'] == 'ahead' and comparison['merge_base_commit']['sha'] == sha,
                'Not a descendant of the built revision')
    require(github('git/ref/heads/main')['object']['sha'] == tip, 'Main moved')


def snapshot(verify):
    report = output(verify)
    digest = re.search(r'release=([a-f0-9]{64})$', report)
    invocation = output('systemctl', 'show', HA, '-p', 'InvocationID', '--value')
    require(digest and re.fullmatch('[0-9a-f]{32}', invocation)
            and output('systemctl', 'show', HA, '-p', 'NeedDaemonReload', '--value') == 'no', 'HA unsettled')
    return {'ha': digest[1], 'invocation': invocation}


def guard(old, target):
    for unit in (HA, 'postgresql.service'):
        for suffix in (unit, unit + '.d', 'multi-user.target.wants/' + unit):
            path = 'etc/systemd/system/' + suffix
            if suffix == unit or os.path.lexists(old / path) or os.path.lexists(target / path):
                subprocess.run(['diff', '-qr', old / path, target / path], stdout=subprocess.DEVNULL, check=True)
        for root in ('/run/systemd/system', '/run/systemd/system.control', '/etc/systemd/system.control'):
            require(not any(os.path.lexists(Path(root) / (unit + suffix)) for suffix in ('', '.d')), 'Protected override')
    plan = subprocess.check_output([target / 'bin/switch-to-configuration', 'dry-activate'],
                                   stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True)
    require(not re.search(r'home-assistant|postgresql|dbus|bluetooth|networking|systemd-(udevd|networkd|resolved)|NetworkManager|tailscaled', plan),
            'Dry activation may interrupt HA or connectivity')


def signed(stream, work, namespace):
    message = stream.readline(4096)
    signature = work / 'manifest.sig'
    signature.write_bytes(base64.b64decode(stream.readline(2048).rstrip(), validate=True))
    subprocess.run(['ssh-keygen', '-Y', 'verify', '-f', STATE / 'allowed_signers', '-I', 'deploy-nuc',
                    '-n', namespace, '-s', signature], input=message, check=True, stdout=subprocess.DEVNULL)
    return json.loads(message)


def receive(stream, work, operation, run, old, namespace):
    m = signed(stream, work, namespace)
    require(m['run'] == run and m['operation'] == operation and m['base'] == str(old), 'Wrong run, direction or base')
    require(not (STATE / run).exists(), 'Run already claimed')
    admit(m, home=namespace == 'nuc-home-v1')
    if operation == 'reboot':
        require(m['target'] == str(old) and m['size'] == 0 and m['revision'] == m['sha'], 'Not the running revision')
    elif operation == 'revert':
        last = json.loads((STATE / 'last.json').read_text())
        require(last['operation'] == 'system' and last['run'] == m['undo'] and last['target'] == str(old)
                and last['base'] == m['target'] and last['previousRevision'] == m['revision']
                and m['size'] == 0, 'Rollback must reverse the last verified installation')
    else:
        require(m['revision'] == m['sha'] and 0 < m['size'] <= 8 * 1024**3, 'Wrong revision or archive size')
        archive = work / 'closure.zst'
        remaining = m['size']
        digest = hashlib.sha256()
        with archive.open('wb') as dest:
            while remaining:
                chunk = stream.read(min(remaining, 1024**2))
                require(chunk, 'Incomplete transfer')
                dest.write(chunk)
                digest.update(chunk)
                remaining -= len(chunk)
        require(digest.hexdigest() == m['digest'], 'Archive mismatch')
        # Only authenticated bytes ever reach privileged Nix deserialization.
        with subprocess.Popen(['zstd', '-dc', archive], stdout=subprocess.PIPE) as unpack:
            subprocess.run(['nix-store', '--import'], stdin=unpack.stdout, stdout=subprocess.DEVNULL, check=True)
            require(unpack.wait() == 0, 'Invalid compression')
    return m


def lab_health():
    require(os.uname().nodename == 'nuc-lab', 'Wrong host')
    require(output('systemctl', 'is-system-running') == 'running', 'Lab not healthy')
    subprocess.run(['systemctl', 'is-active', '--quiet', 'sshd'], check=True)
    subprocess.run(['systemctl', 'is-active', '--quiet', 'tailscaled'], check=True)
    require(output('findmnt', '-M', '/boot', '-no', 'FSTYPE') == 'vfat', 'Missing ESP')
    for path, volume in {
        '/': 'root', '/persist': 'persist', '/nix': 'nix', '/home': 'home', '/.snapshots': 'snapshots',
        '/srv/workloads': 'workloads', '/srv/development': 'development', '/var/lib/amp-orbs': 'amp-orbs',
        '/var/lib/nixos': 'persist/lab-state/nixos', '/var/lib/systemd': 'persist/lab-state/systemd',
        '/var/lib/tailscale': 'persist/lab-state/tailscale',
    }.items():
        require(output('findmnt', '-M', path, '-no', 'FSROOT') == '/@' + volume, 'Wrong mount: ' + path)
    require(Path('/etc/machine-id').read_bytes() == Path('/persist/lab-state/machine-id').read_bytes(), 'Identity mismatch')
    return dict(boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip(), root=output('btrfs', 'inspect-internal', 'rootid', '/'),
                identity=hashlib.sha256(Path('/etc/machine-id').read_bytes()).hexdigest())


def install(verify, operation, run, command):
    os.umask(0o077)
    os.chdir('/')
    lab = verify == 'nuc-lab'
    namespace = 'nuc-lab-v1' if lab else 'nuc-home-v1'
    require(re.fullmatch('[1-9][0-9]*', run) and (operation in ('system', 'revert') or (lab and operation == 'reboot')), 'Invalid peer')
    pending = STATE / 'pending.json'
    last = STATE / 'last.json'
    if lab and command in ('system-base', 'system-verify'):
        with tempfile.TemporaryDirectory(dir=STATE) as work:
            request = signed(sys.stdin.buffer, Path(work), namespace)
        require(request['command'] == command and request['run'] == run and request['operation'] == operation,
                'Wrong signed command')
        if command == 'system-verify':
            m = json.loads(pending.read_text())
            require(m['run'] == run and m['operation'] == operation and request['sha'] == m['sha'], 'Wrong pending run')
            require(not PROBE.exists() and str(CURRENT.resolve()) == str(PROFILE.resolve()) == m['target'], 'Boot not complete')
            after = lab_health()
            require(after['boot'] != m['boot'] and after['root'] != m['root'] and after['identity'] == m['identity'], 'Root or identity check failed')
            admit(m)
            receipt = dict(run=run, target=m['target'], revision=m['revision'], boot=after['boot'], root=after['root'])
            if (CHECKS / 'transfer.pub').is_file():
                public = (CHECKS / 'transfer.pub').read_text().strip()
                if re.fullmatch(r'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI[A-Za-z0-9+/]{43} lab-transfer', public):
                    receipt['transferKey'] = public
                receipt['preflight'] = {name: (CHECKS / name).is_file() for name in (
                    'storage', 'vaapi', 'audiobooks.ok', 'movies.ok', 'shows.ok', 'downloads.ok',
                    'containers.ok', 'tailnet.ok', 'restricted', 'credentials', 'images', 'volumes')}
            pending.replace(last if operation != 'reboot' else STATE / 'reboot.json')
            if operation == 'system' and request.get('handoff') is True and receipt.get('preflight') and all(receipt['preflight'].values()):
                # The signed boot is complete. Never retry the install to recover a data transfer.
                subprocess.run(['systemctl', 'start', 'lab-move.service'], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
                receipt['handoff'] = {}
                for app in ('audiobookshelf', 'jellyfin', 'media', 'sparkyfitness', 'open-wearables', 'latitude'):
                    progress = CHECKS / app
                    stage = progress.read_text().strip() if progress.is_file() else 'waiting'
                    receipt['handoff'][app] = stage if re.fullmatch(r'[a-z-]{1,32}', stage) else 'unknown'
            print(json.dumps(receipt))
            return
        admit(request)
    require(not pending.exists(), 'Reconcile pending switch before another request')
    before = lab_health() if lab else snapshot(verify)
    old = CURRENT.resolve(strict=True)
    previous = output(old / 'sw/bin/nixos-version', '--configuration-revision')
    if not lab and operation == 'system' and command == 'repair-audiobookshelf':
        m = json.loads(last.read_text())
        require(m['run'] == run and m['operation'] == operation and m.get('repairAudiobookshelf') is True
                and m['target'] == str(old) == str(PROFILE.resolve()) and previous == m['sha'],
                'Not the signed provider repair')
        admit(m, home=True)
        (STATE / (run + '.audiobookshelf')).touch(exist_ok=False)
        subprocess.run([sys.executable, '-I', os.environ['AUDIOBOOK_REPAIR']],
                       stdin=subprocess.DEVNULL, check=True, timeout=180)
        require(snapshot(verify) == before, 'HA changed during provider repair')
        return
    if command == 'system-base':
        print(old)
        if operation == 'revert':
            print(last.read_text())
        else:
            for path in output('nix-store', '-qR', old).splitlines():
                print(Path(path).name[:32])
        return
    require(command == 'system-install', 'Unknown command')
    with tempfile.TemporaryDirectory(dir=STATE) as work:
        m = receive(sys.stdin.buffer, Path(work), operation, run, old, namespace)
    target = Path(m['target'])
    host = 'nuc-lab' if lab else 'nuc-home'
    require(re.fullmatch(r'/nix/store/[a-z0-9]{32}-nixos-system-' + host + r'-[\w.+-]+', str(target))
            and (target != old or operation == 'reboot'), 'Wrong NUC system')
    output('nix-store', '-qR', target)
    require(output(target / 'sw/bin/nixos-version', '--configuration-revision') == m['revision'], 'Wrong system revision')
    if not lab:
        guard(old, target)
    admit(m, home=not lab)
    require((lab_health() if lab else snapshot(verify)) == before and CURRENT.resolve() == PROFILE.resolve() == old, 'Host changed')
    m.update(before, previousRevision=previous)
    # Leave the claim and pending marker on any interruption, including loss of SSH.
    with pending.open('x') as receipt:
        json.dump(m, receipt)
        receipt.flush()
        os.fsync(receipt.fileno())
    (STATE / run).touch(exist_ok=False)
    if lab:
        PROBE.touch(exist_ok=False)
        if operation != 'reboot':
            subprocess.run(['nix-env', '-p', PROFILE, '--set', target], check=True, stdout=subprocess.DEVNULL)
            subprocess.run([target / 'bin/switch-to-configuration', 'boot'], check=True, stdout=subprocess.DEVNULL)
        require(PROFILE.resolve() == target and CURRENT.resolve() == old, 'Unexpected live switch')
        subprocess.run(['systemd-run', '--on-active=5s', 'systemctl', 'reboot'], check=True)
        print(json.dumps(dict(run=run, target=str(target), boot=before['boot'])))
        return
    for args in (['nix-env', '-p', PROFILE, '--set', target], [target / 'bin/switch-to-configuration', 'switch']):
        subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    require(CURRENT.resolve() == PROFILE.resolve() == target and snapshot(verify) == before, 'Unverified switch')
    for service in ('sshd', 'tailscaled', 'postgresql'):
        subprocess.run(['systemctl', 'is-active', '--quiet', service], check=True)
    pending.replace(last)
    print(last.read_text())


if __name__ == '__main__':
    if sys.argv[1] == 'nuc-lab':
        STATE = Path('/persist/nuc-lab-install')
    install(*sys.argv[1:])
