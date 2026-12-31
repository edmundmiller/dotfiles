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


class HomeInstall(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = root = Path(temp.name)
        self.env = dict(os.environ, FIX=str(root), RUNNER_TEMP=str(root), GITHUB_STEP_SUMMARY=str(root / 'summary'),
                        DEPLOY_SHA=SHA, GITHUB_RUN_ATTEMPT='1', GITHUB_ACTOR='edmundmiller',
                        GITHUB_TRIGGERING_ACTOR='edmundmiller', PATH=f'{root}:{os.environ["PATH"]}',
                        INSTALLER=str(ROOT / 'hosts/nuc-home/install-system.py'))
        subprocess.run(['ssh-keygen', '-qt', 'ed25519', '-N', '', '-f', root / 'key'], check=True)
        (root / 'allowed_signers').write_text('deploy-nuc namespaces="nuc-home-v1" ' + (root / 'key.pub').read_text())
        self.env['HOME_SIGNER'] = (root / 'key').read_text()

        def script(path, body):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('#!/bin/bash\nset -eu\n' + body)
            path.chmod(0o755)

        def system(rev):
            tree = root / 'nixos-system-nuc-home-test'
            units = tree / 'etc/systemd/system'
            units.mkdir(parents=True, exist_ok=True)
            for name in ('home-assistant', 'postgresql'):
                (units / (name + '.service')).write_text(name)
            script(tree / 'sw/bin/nixos-version', 'echo ' + rev)
            script(tree / 'bin/switch-to-configuration', '''
if [[ $1 == dry-activate ]]; then echo "${PLAN:-would reload sshd.service}"; exit 0; fi
[[ $1 == switch ]]
ln -sfn "${0%/bin/*}" "$FIX/current"
touch "$FIX/switched"
''')
            return subprocess.check_output(['nix-store', '--add', tree], text=True).strip()

        self.old, self.new = system('b' * 40), system(SHA)
        (root / 'current').symlink_to(self.old)
        (root / 'profile').symlink_to(self.old)
        (root / 'home-system').symlink_to(self.new)
        script(root / 'gh', '''
if [[ $2 == */heads/main ]]; then echo "$DEPLOY_SHA"; else
  echo "{\\"workflow_runs\\":[{\\"head_sha\\":\\"$DEPLOY_SHA\\",\\"id\\":7,\\"run_attempt\\":1,\\"status\\":\\"completed\\",\\"conclusion\\":\\"success\\"}]}"
fi''')
        script(root / 'verify', '''
echo "Running and boot profile: $(readlink -f "$FIX/current") revision=$("$FIX/current/sw/bin/nixos-version")"
printf 'Verified nuc-home home-assistant/household nuc-configuration release=%064d\\n' 1''')
        script(root / 'systemctl', '''
if [[ $1 == show && $4 == InvocationID ]]; then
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
    assert path == 'git/ref/heads/main'
    return dict(object=dict(sha=sha))
install.__globals__.update(STATE=root, CURRENT=root/'current', PROFILE=root/'profile', github=github)
install('verify', os.environ['HA_OPERATION'][8:], os.environ['GITHUB_RUN_ID'], sys.argv[1])
''')

    def dispatch(self, run='123', undo='', **env):
        (self.root / 'manifest.sig').unlink(missing_ok=True)
        return subprocess.run(['bash', 'scripts/ha-home.sh'], cwd=ROOT, capture_output=True, text=True,
                              env=dict(self.env, HA_OPERATION='ha-home-revert' if undo else 'ha-home-system',
                                       HA_ADMISSION=undo, GITHUB_RUN_ID=run) | env, timeout=30)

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
