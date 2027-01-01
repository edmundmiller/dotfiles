"""Exercise the workflow wire format with real SSH signatures and disposable Nix systems."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SHA = 'a' * 40


class InstallFixture(unittest.TestCase):
    host = 'home'

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = root = Path(temp.name)
        self.env = dict(os.environ, FIX=str(root), RUNNER_TEMP=str(root), GITHUB_STEP_SUMMARY=str(root / 'summary'),
                        DEPLOY_SHA=SHA, GITHUB_RUN_ATTEMPT='1', GITHUB_ACTOR='edmundmiller',
                        GITHUB_TRIGGERING_ACTOR='edmundmiller', PATH=f'{root}:{os.environ["PATH"]}',
                        INSTALLER=str(ROOT / 'hosts/spares/install-system.py'))
        subprocess.run(['ssh-keygen', '-qt', 'ed25519', '-N', '', '-f', root / 'key'], check=True)
        (root / 'allowed_signers').write_text(f'deploy-nuc namespaces="nuc-{self.host}-v1" ' + (root / 'key.pub').read_text())
        self.env[self.host.upper() + '_SIGNER'] = (root / 'key').read_text()

        def script(path, body):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('#!/bin/bash\nset -eu\n' + body)
            path.chmod(0o755)

        def system(rev):
            tree = root / f'nixos-system-nuc-{self.host}-test'
            units = tree / 'etc/systemd/system'
            units.mkdir(parents=True, exist_ok=True)
            for name in ('home-assistant', 'postgresql'):
                (units / (name + '.service')).write_text(name)
            script(tree / 'sw/bin/nixos-version', 'echo ' + rev)
            script(tree / 'bin/switch-to-configuration', '''
if [[ $1 == dry-activate ]]; then echo "${PLAN:-would reload sshd.service}"; exit 0; fi
if [[ $1 == boot ]]; then touch "$FIX/staged"; exit 0; fi
[[ $1 == switch ]]
ln -sfn "${0%/bin/*}" "$FIX/current"
touch "$FIX/switched"
''')
            return subprocess.check_output(['nix-store', '--add', tree], text=True).strip()

        self.old, self.new = system('b' * 40), system(SHA)
        (root / 'current').symlink_to(self.old)
        (root / 'profile').symlink_to(self.old)
        (root / f'{self.host}-system').symlink_to(self.new)
        if self.host == 'lab':
            script(root / 'ssh-keyscan', '''
echo '# nuc-lab:22 SSH-2.0-OpenSSH_10.2'
echo fixture
if [[ -n ${EXTRA_KEY:-} ]]; then echo extra; fi''')
            script(root / 'ssh-keygen', f'''
if [[ $1 == -lf ]]; then echo "256 $PIN"; exit; fi
exec {shutil.which('ssh-keygen')} "$@"''')
            script(root / 'sleep', 'exit 0')
            script(root / 'systemd-run', '''
[[ $* == '--on-active=5s systemctl reboot' && -f $FIX/probe ]]
echo "$GITHUB_RUN_ID" > "$FIX/boot"
ln -sfn "$(readlink "$FIX/profile")" "$FIX/current"
rm "$FIX/probe"''')
        script(root / 'gh', '''
if [[ $2 == */heads/main ]]; then echo "${LIVE_MAIN:-$DEPLOY_SHA}"; else
  echo "{\\"workflow_runs\\":[{\\"head_sha\\":\\"$DEPLOY_SHA\\",\\"id\\":7,\\"run_attempt\\":1,\\"status\\":\\"completed\\",\\"conclusion\\":\\"success\\"}]}"
fi''')
        script(root / 'verify', '''
echo "Running and boot profile: $(readlink -f "$FIX/current") revision=$("$FIX/current/sw/bin/nixos-version")"
printf 'Verified nuc-home home-assistant/household nuc-configuration release=%064d\\n' 1''')
        script(root / 'systemctl', '''
if [[ $* == 'start lab-move.service' ]]; then
  test -f "$FIX/last.json" && test ! -e "$FIX/pending.json" || exit 1
  for name in audiobookshelf jellyfin media sparkyfitness open-wearables latitude; do
    echo verified > "$FIX/checks/$name"
  done
elif [[ $1 == show && $4 == InvocationID ]]; then
  if [[ -f $FIX/switched && -n ${RESTART:-} ]]; then printf '%032d' 2; else printf '%032d' 1; fi
elif [[ $1 == show ]]; then echo no; else [[ $1 == is-active ]]; fi''')
        script(root / 'nix-env', '[[ $2 == "$FIX/profile" && $3 == --set ]]; ln -sfn "$4" "$2"')
        script(root / 'nix-store', f'''
if [[ $1 == --import ]]; then exec {shutil.which('nix-store')} --store "$FIX/isolated" --import; fi
exec {shutil.which('nix-store')} "$@"''')
        script(root / 'ssh', '''
if [[ ${!#} == ha-verify ]]; then exec verify; fi
if [[ ${!#} == system-install && -n ${TAMPER:-} ]]; then
  python3 -c 'import sys; b=sys.stdin.buffer.read(); sys.stdout.buffer.write(b[:-1]+bytes([b[-1]^1]))' | python3 "$FIX/host.py" system-install
  exit $?
fi
exec python3 "$FIX/host.py" "${!#}"''')
        (root / 'host.py').write_text('''
import os, runpy, sys
from pathlib import Path
root = Path(os.environ['FIX'])
install = runpy.run_path(os.environ['INSTALLER'])['install']
sha = os.environ['DEPLOY_SHA']
def github(path):
    if path.startswith('actions/runs/'):
        return dict(path='.github/workflows/deploy-nuc.yml', event='workflow_dispatch', head_branch='main',
                    head_sha=sha, run_attempt=1, status='in_progress', actor=dict(login='edmundmiller'),
                    triggering_actor=dict(login='edmundmiller'))
    if path.startswith('actions/workflows/'):
        return dict(workflow_runs=[dict(path='.github/workflows/ci.yml', event='push', head_branch='main',
                    head_sha=sha, id=7, run_attempt=1, status='completed', conclusion=os.getenv('CI_STATE', 'success'))])
    if path.startswith('compare/'):
        assert path == 'compare/' + sha + '...' + os.environ['LIVE_MAIN'] + '?per_page=1'
        return dict(status=os.getenv('ANCESTRY', 'ahead'), merge_base_commit=dict(sha=sha))
    assert path == 'git/ref/heads/main'
    return dict(object=dict(sha=os.getenv('HOST_MAIN', os.getenv('LIVE_MAIN', sha))))
install.__globals__.update(STATE=root, CURRENT=root/'current', PROFILE=root/'profile', github=github)
if 'OPERATION' in os.environ:
    def health():
        boot = (root/'boot').read_text().strip() if (root/'boot').exists() else '0'
        return dict(boot=boot, root='0' if os.getenv('STALE') else boot, identity='fixture')
    install.__globals__.update(PROBE=root/'probe', CHECKS=root/'checks', lab_health=health)
    install('nuc-lab', os.environ['OPERATION'][4:], os.environ['GITHUB_RUN_ID'], sys.argv[1])
else:
    install('verify', os.environ['HA_OPERATION'][8:], os.environ['GITHUB_RUN_ID'], sys.argv[1])
''')


class LabInstall(InstallFixture):
    host = 'lab'

    def test_key_requires_lab_destination_and_deploy_peer(self):
        cli = self.root / 'tailscale'
        cli.write_text('#!/bin/sh\nif [ "$1" = status ]; then echo "$LOCAL"; else echo "$PEER"; fi\n')
        cli.chmod(0o755)
        key = 'A' * 68

        def authorize(name='lab-system-321', tag='github-nuc-deploy', dest='100.77.2.3', local='nuc-lab'):
            peer = dict(Name=name + '.cinnamon-rooster.ts.net.', Tags=['tag:' + tag], Addresses=['100.76.1.2/32'])
            node = dict(Tags=['tag:' + local], TailscaleIPs=['100.77.2.3'])
            return subprocess.check_output(
                ['bash', ROOT / 'hosts/nuc-lab/actions-key.sh', 'emiller', 'ssh-ed25519', key,
                 f'{dest} 22 100.76.1.2 3456'], text=True,
                env=dict(self.env, command='/fixture', recovery='/review', LOCAL=json.dumps({'Self': node}), PEER=json.dumps({'Node': peer})),
            ).strip()

        self.assertEqual(authorize(), f'from="100.76.1.2",restrict,command="/fixture system 321" ssh-ed25519 {key}')
        review = 'open-wearables-review-321'
        self.assertEqual(authorize(review, 'github-wearables'),
                         f'from="100.76.1.2",restrict,command="/review" ssh-ed25519 {key}')
        self.assertEqual(authorize(review), '')
        self.assertEqual(authorize(tag='github-wearables'), '')
        self.assertEqual(authorize(review, 'github-wearables', local='nuc-home'), '')
        self.assertEqual(authorize(name='ha-home-system-321'), '')
        self.assertEqual(authorize(tag='server'), '')
        self.assertEqual(authorize(dest='192.168.1.63'), '')
        self.assertEqual(authorize(local='nuc-home'), '')

    def dispatch(self, run='123', operation='system', undo='', **env):
        return subprocess.run(['bash', 'scripts/nuc-lab.sh'], cwd=ROOT, capture_output=True, text=True,
                              env=dict(self.env, OPERATION='lab-' + operation, UNDO_RUN=undo, GITHUB_RUN_ID=run,
                                       PIN='SHA256:QDvxnrZzlntuWhLuHDaGV01nafkb6lMF7Mcq/3c1IaE') | env, timeout=30)

    def test_boot_reboot_then_reverse(self):
        for run, operation, undo, target in [('123', 'system', '', self.new), ('124', 'reboot', '', self.new),
                                             ('125', 'revert', '123', self.old)]:
            result = self.dispatch(run, operation, undo)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((self.root / 'staged').exists())
            self.assertFalse((self.root / 'switched').exists())
            receipt = json.loads(result.stdout)
            self.assertEqual((receipt['target'], receipt['boot']), (target, run))

    def test_handoff_needs_signed_opt_in_and_complete_preflight(self):
        checks = self.root / 'checks'
        checks.mkdir()
        for name in ('transfer.pub storage vaapi audiobooks.ok movies.ok shows.ok downloads.ok '
                     'containers.ok tailnet.ok restricted credentials images volumes').split():
            (checks / name).touch()
        self.assertEqual(self.dispatch().returncode, 0)
        self.assertFalse((checks / 'jellyfin').exists())
        self.assertEqual(self.dispatch('124', 'revert', '123').returncode, 0)
        (checks / 'volumes').unlink()
        self.assertNotEqual(self.dispatch('125', LAB_HANDOFF='true').returncode, 0)
        self.assertFalse((checks / 'jellyfin').exists())
        self.assertEqual(self.dispatch('126', 'revert', '125').returncode, 0)
        (checks / 'volumes').touch()
        result = self.dispatch('127', LAB_HANDOFF='true')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['handoff']['jellyfin'], 'verified')

    def test_reject_before_boot(self):
        self.assertNotEqual(self.dispatch(PIN='wrong').returncode, 0)
        self.assertNotEqual(self.dispatch(EXTRA_KEY='yes').returncode, 0)
        self.assertIn('CI changed', self.dispatch(CI_STATE='failure').stderr)
        self.assertIn('Archive mismatch', self.dispatch(TAMPER='yes').stderr)
        self.assertIn('Wrong system revision', self.dispatch(operation='reboot').stderr)
        (self.root / 'allowed_signers').write_text('deploy-nuc namespaces="nuc-home-v1" ' + (self.root / 'key.pub').read_text())
        self.assertNotEqual(self.dispatch().returncode, 0)
        self.assertFalse((self.root / 'staged').exists())

    def test_no_receipt_for_same_root(self):
        self.assertIn('Root or identity check failed', self.dispatch(STALE='1').stderr)
        self.assertTrue((self.root / 'pending.json').exists())
        self.assertFalse((self.root / 'last.json').exists())


class HomeInstall(InstallFixture):
    def dispatch(self, run='123', undo='', **env):
        (self.root / 'manifest.sig').unlink(missing_ok=True)
        return subprocess.run(['bash', 'scripts/ha-home.sh'], cwd=ROOT, capture_output=True, text=True,
                              env=dict(self.env, HA_OPERATION='ha-home-revert' if undo else 'ha-home-system',
                                       HA_ADMISSION=undo, GITHUB_RUN_ID=run) | env, timeout=30)

    def test_only_the_signed_equivalent_descendant_can_replace_main(self):
        tip = 'c' * 40
        self.assertNotEqual(self.dispatch(LIVE_MAIN=tip).returncode, 0)
        env = dict(HOME_EQUIVALENT_MAIN=tip, LIVE_MAIN=tip)
        self.assertIn('Not a descendant', self.dispatch(**env, ANCESTRY='diverged').stderr)
        self.assertIn('Main moved', self.dispatch(**env, HOST_MAIN='d' * 40).stderr)
        self.assertIn('CI changed', self.dispatch(**env, CI_STATE='failure').stderr)
        self.assertFalse((self.root / 'switched').exists())
        result = self.dispatch(**env)
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = json.loads((self.root / 'summary').read_text())
        self.assertEqual((receipt['sha'], receipt['revision'], receipt['equivalentMain']), (SHA, SHA, tip))
        self.assertNotEqual(self.dispatch('124', '123', **env).returncode, 0)

    def test_provider_repair_requires_signed_opt_in_and_runs_once(self):
        repair = self.root / 'repair.py'
        repair.write_text('print("verified audio")')
        self.env['AUDIOBOOK_REPAIR'] = str(repair)
        command = ['python3', self.root / 'host.py', 'repair-audiobookshelf']
        env = dict(self.env, HA_OPERATION='ha-home-system', GITHUB_RUN_ID='123')
        self.assertEqual(self.dispatch().returncode, 0)
        self.assertIn('Not the signed provider repair', subprocess.run(
            command, env=env, capture_output=True, text=True).stderr)
        self.assertEqual(self.dispatch('124', '123').returncode, 0)
        result = self.dispatch('125', HA_ADMISSION='repair-audiobookshelf')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('verified audio', result.stdout)
        replay = subprocess.run(command, env=dict(env, GITHUB_RUN_ID='125'), capture_output=True, text=True)
        self.assertNotEqual(replay.returncode, 0)
        self.assertNotIn('verified audio', replay.stdout)

    def test_install_and_only_its_exact_reverse(self):
        result = self.dispatch()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.root / 'isolated' / self.new.lstrip('/') / 'bin/switch-to-configuration').exists())
        receipt = json.loads((self.root / 'summary').read_text())
        self.assertEqual((receipt['base'], receipt['target'], receipt['ci']), (self.old, self.new, [7, 1]))
        self.assertNotEqual(self.dispatch('124', '999').returncode, 0)
        self.assertEqual(str((self.root / 'current').resolve()), self.new)
        result = self.dispatch('125', '123')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(str((self.root / 'current').resolve()), self.old)
        self.assertIn('already claimed', self.dispatch().stderr)

    def test_refuse_before_switch(self):
        self.assertIn('Archive mismatch', self.dispatch(TAMPER='yes').stderr)
        self.assertFalse((self.root / 'isolated').exists())
        for plan in ('would reload home-assistant.service', 'would restart postgresql.service', 'would stop dbus.service'):
            self.assertIn('may interrupt', self.dispatch(PLAN=plan).stderr)
        self.assertIn('CI changed', self.dispatch(CI_STATE='failure').stderr)
        (self.root / 'allowed_signers').write_text('')
        self.assertIn('verify', self.dispatch().stderr)
        self.assertFalse((self.root / 'switched').exists())
        self.assertEqual(str((self.root / 'profile').resolve()), self.old)

    def test_uncertain_switch_blocks_replay(self):
        self.assertIn('Unverified switch', self.dispatch(RESTART='yes').stderr)
        self.assertFalse((self.root / 'last.json').exists())
        self.assertIn('pending switch', self.dispatch('126').stderr)
