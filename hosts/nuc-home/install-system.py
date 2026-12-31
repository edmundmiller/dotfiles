"""Forced command, under nixos-deploy.lock. Never build or evaluate on nuc-home."""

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


def require(ok, reason):
    if not ok:
        raise SystemExit(reason)


def output(*args):
    return subprocess.check_output(args, stdin=subprocess.DEVNULL, text=True).strip()


def github(path):
    return json.loads(output('curl', '-qfsS', '--max-time', '15', '-H', 'Cache-Control: no-cache',
                             'https://api.github.com/repos/edmundmiller/dotfiles/' + path))


def admit(m):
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
    require(github('git/ref/heads/main')['object']['sha'] == sha, 'Main moved')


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


def receive(stream, work, operation, run, old):
    message = stream.readline(4096)
    signature = work / 'manifest.sig'
    signature.write_bytes(base64.b64decode(stream.readline(2048).rstrip(), validate=True))
    subprocess.run(['ssh-keygen', '-Y', 'verify', '-f', STATE / 'allowed_signers', '-I', 'deploy-nuc',
                    '-n', 'nuc-home-v1', '-s', signature], input=message, check=True, stdout=subprocess.DEVNULL)
    m = json.loads(message)
    require(m['run'] == run and m['operation'] == operation and m['base'] == str(old), 'Wrong run, direction or base')
    require(not (STATE / run).exists(), 'Run already claimed')
    admit(m)
    if operation == 'revert':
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


def install(verify, operation, run, command):
    os.umask(0o077)
    os.chdir('/')
    require(re.fullmatch('[1-9][0-9]*', run) and operation in ('system', 'revert'), 'Invalid peer')
    pending = STATE / 'pending.json'
    last = STATE / 'last.json'
    require(not pending.exists(), 'Reconcile pending switch before another request')
    before = snapshot(verify)
    old = CURRENT.resolve(strict=True)
    previous = output(old / 'sw/bin/nixos-version', '--configuration-revision')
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
        m = receive(sys.stdin.buffer, Path(work), operation, run, old)
    target = Path(m['target'])
    require(re.fullmatch(r'/nix/store/[a-z0-9]{32}-nixos-system-nuc-home-[\w.+-]+', str(target)) and target != old,
            'Expected a different nuc-home system')
    output('nix-store', '-qR', target)
    require(output(target / 'sw/bin/nixos-version', '--configuration-revision') == m['revision'], 'Wrong system revision')
    guard(old, target)
    admit(m)
    require(snapshot(verify) == before and CURRENT.resolve() == PROFILE.resolve() == old, 'Host changed')
    m.update(before, previousRevision=previous)
    # Leave the claim and pending marker on any interruption, including loss of SSH.
    with pending.open('x') as receipt:
        json.dump(m, receipt)
        receipt.flush()
        os.fsync(receipt.fileno())
    (STATE / run).touch(exist_ok=False)
    for args in (['nix-env', '-p', PROFILE, '--set', target], [target / 'bin/switch-to-configuration', 'switch']):
        subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    require(CURRENT.resolve() == PROFILE.resolve() == target and snapshot(verify) == before, 'Unverified switch')
    for service in ('sshd', 'tailscaled', 'postgresql'):
        subprocess.run(['systemctl', 'is-active', '--quiet', service], check=True)
    pending.replace(last)
    print(last.read_text())


if __name__ == '__main__':
    install(*sys.argv[1:])
