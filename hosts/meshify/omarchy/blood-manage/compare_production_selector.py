"""Disposable fixtures for the explicit production selector and update gates."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from compare_file_reconciliation import DESIRED, OMARCHY, PLANNER, PLUGIN_ID, Fixture


class ProductionSelectorTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="omarchy-selector-")
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.bash = Fixture(root / "bash", False)
        self.blood = Fixture(root / "blood", True)
        self.blood.command = self.blood.module / "manage"
        self.blood.env["MESHIFY_OMARCHY_ENGINE"] = "blood"

    def test_explicit_bash_rollback_works_without_planner(self):
        self.bash.live(DESIRED, 0o600)
        marker = self.bash.root / "planner-called"
        planner = self.bash.root / "planner"
        planner.write_text('#!/bin/sh\ntouch "$PLANNER_CALL_MARKER"\nexit 44\n')
        planner.chmod(0o755)
        self.bash.env.update(OMARCHY_BLOOD_PLAN=str(planner), PLANNER_CALL_MARKER=str(marker))
        self.bash.keep_engine_notice = True
        status, out, err = self.bash.invoke("check")
        self.assertEqual((status, err), (0, "manage: selected Bash engine\n"))
        self.assertIn("check: ok", out)
        self.assertFalse(marker.exists())

    def test_unset_selects_blood_and_never_falls_back(self):
        del self.blood.env["MESHIFY_OMARCHY_ENGINE"]
        status, out, err = self.blood.invoke("restore")
        self.assertEqual(status, 0, err)
        self.assertIn("selected Blood engine", err)
        self.assertEqual(self.blood.target.read_bytes(), DESIRED)
        self.blood.target.unlink()
        self.blood.env["OMARCHY_BLOOD_PLAN"] = "/no-planner"
        status, out, err = self.blood.invoke("restore")
        self.assertEqual((status, out), (1, ""))
        self.assertIn("setup-omarchy-blood", err)
        self.assertFalse(self.blood.target.exists())

    def test_missing_planner_refuses_before_lock_or_changes(self):
        self.blood.env["OMARCHY_BLOOD_PLAN"] = "/no-planner"
        status, out, err = self.blood.invoke("restore")
        self.assertEqual((status, out), (1, ""))
        self.assertIn("Blood planner unavailable", err)
        self.assertIn("MESHIFY_OMARCHY_ENGINE=bash", err)
        self.assertFalse(self.blood.state.exists())
        self.assertFalse(self.blood.target.exists())

    def test_wrong_planner_protocol_refuses_before_lock_or_changes(self):
        planner = self.blood.root / "wrong-planner"
        planner.write_text('#!/bin/sh\nprintf "old protocol\\n"\n')
        planner.chmod(0o755)
        self.blood.env["OMARCHY_BLOOD_PLAN"] = str(planner)
        status, out, err = self.blood.invoke("restore")
        self.assertEqual((status, out), (1, ""))
        self.assertIn("Blood planner protocol mismatch", err)
        self.assertFalse(self.blood.state.exists())

    @unittest.skipUnless(sys.platform.startswith("linux"), "requires a Linux ELF planner")
    def test_wrong_architecture_planner_refuses_before_lock(self):
        fixture = self.blood
        planner = fixture.root / "wrong-arch"
        elf = bytearray(PLANNER.read_bytes())
        self.assertEqual(elf[:4], b"\x7fELF")
        elf[18:20] = bytes(2)  # EM_NONE is never a runnable machine, even under emulation.
        planner.write_bytes(elf)
        planner.chmod(0o755)
        fixture.env["OMARCHY_BLOOD_PLAN"] = str(planner)
        status, out, err = fixture.invoke("restore")
        self.assertEqual((status, out), (1, ""))
        self.assertIn("Blood planner protocol mismatch", err)
        self.assertFalse(fixture.state.exists())

    def test_selector_does_not_retry_bash_after_planner_failure(self):
        planner = self.blood.root / "failing-planner"
        planner.write_text(
            '#!/bin/sh\n'
            'if [ "$1" = planner-protocol ]; then exec "$FIXTURE_REAL_PLANNER" "$@"; fi\n'
            'exit 42\n'
        )
        planner.chmod(0o755)
        self.blood.env.update(OMARCHY_BLOOD_PLAN=str(planner), FIXTURE_REAL_PLANNER=str(PLANNER))
        status, out, err = self.blood.invoke("restore")
        self.assertEqual(status, 1)
        self.assertNotIn("restore: installed", out)
        self.assertIn("selected Blood engine", err)
        self.assertIn("Blood file reconciliation failed (restore-file)", err)
        self.assertFalse(self.blood.target.exists())

    def test_default_planner_is_from_caller_home_not_target(self):
        path = self.blood.home / ".local/libexec/meshify-omarchy/omarchy-manage-plan"
        path.parent.mkdir(parents=True)
        shutil.copy2(PLANNER, path)
        del self.blood.env["OMARCHY_BLOOD_PLAN"]
        other = self.blood.root / "target-home"
        other.mkdir()
        self.blood.target.write_bytes(b"caller file")
        status, out, err = self.blood.invoke("restore", "--home", str(other))
        self.assertEqual(status, 0, err)
        self.assertIn("selected Blood engine", err)
        self.assertIn("restore: changed 1 file(s)", out)
        self.assertEqual(self.blood.target.read_bytes(), b"caller file")
        self.assertEqual((other / ".config/omarchy/preferences.json").read_bytes(), DESIRED)

    def test_installer_rejects_corrupt_compiler_before_replacing_planner(self):
        fixture = self.blood
        planner = fixture.home / ".local/libexec/meshify-omarchy/omarchy-manage-plan"
        planner.parent.mkdir(parents=True)
        planner.write_bytes(b"known previous planner")
        tools = fixture.root / "compiler-tools"
        tools.mkdir()
        for name, body in {
            "uname": 'case "$1" in -s) echo Linux;; -m) echo x86_64;; esac',
            "curl": '''
while [ "$#" -gt 1 ]; do
  case "$1" in
    https://github.com/anomalyco/blood/releases/download/v0.0.19/blood-0.0.19-linux-x86_64.tar.gz) selected=yes ;;
    -o) [ "${selected-}" = yes ] || exit 9; printf "corrupt archive" > "$2"; exit ;;
  esac
  shift
done
exit 9
''',
        }.items():
            command = tools / name
            command.write_text(f"#!/bin/sh\n{body}\n")
            command.chmod(0o755)
        result = subprocess.run(
            ["bash", OMARCHY / "setup-omarchy-blood"], cwd=fixture.home,
            env={**fixture.env, "PATH": f"{tools}:{fixture.env['PATH']}"},
            capture_output=True, text=True, timeout=15,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Blood archive checksum mismatch", result.stderr)
        self.assertEqual(planner.read_bytes(), b"known previous planner")

    def install_fixture_command(self, name, body):
        tools = self.blood.root / "signal-tools"
        tools.mkdir(exist_ok=True)
        if not self.blood.env["PATH"].startswith(f"{tools}:"):
            self.blood.env["PATH"] = f"{tools}:{self.blood.env['PATH']}"
        command = tools / name
        command.write_text(f"#!/bin/bash\nset -eu\n{body}\n")
        command.chmod(0o755)
        return command

    def invoke_with_signal(self, signal, *args):
        fixture = self.blood
        return subprocess.run(
            ["bash", "-c", 'export FIXTURE_MANAGE_PID=$$; exec "$@"', "bash", fixture.command, *args],
            cwd=fixture.home, env={**fixture.env, "FIXTURE_SIGNAL": signal},
            capture_output=True, text=True, timeout=15,
        )

    def assert_mutation_lock_released(self):
        result = subprocess.run(
            ["flock", "-n", self.blood.state / "manage.lock", "true"],
            env=self.blood.env, capture_output=True, timeout=5,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def assert_interrupt_after_backup(self, signal, code):
        fixture = self.blood
        original = b"locally changed\n"
        fixture.live(original, 0o640)
        fixture.env["FIXTURE_REAL_CP"] = shutil.which("cp")
        self.install_fixture_command("cp", '''
"$FIXTURE_REAL_CP" "$@"
if [[ ${1-} == -p && ${@: -1} == */meshify-omarchy/backups/* ]]; then
  kill -s "$FIXTURE_SIGNAL" "$FIXTURE_MANAGE_PID"
fi
''')
        result = self.invoke_with_signal(signal, "restore", "--no-system", "--no-secrets")
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertEqual(fixture.target.read_bytes(), original)
        self.assertEqual(fixture.target.stat().st_mode & 0o777, 0o640)
        (backup,) = (fixture.state / "backups").glob("*/.config/omarchy/preferences.json")
        self.assertEqual(backup.read_bytes(), original)
        self.assertNotIn("restore: installed", result.stdout)
        self.assert_mutation_lock_released()

    def test_sigint_after_backup_preserves_old_file(self):
        self.assert_interrupt_after_backup("INT", 130)

    def test_sigterm_after_backup_preserves_old_file(self):
        self.assert_interrupt_after_backup("TERM", 143)

    def assert_interrupt_during_update(self, signal, code):
        fixture = self.blood
        old, new, _ = fixture.publish_fixture_plugin("changed")
        fixture.env.pop("OMARCHY_BLOOD_FIXTURE_ROOT")
        lock = fixture.module / "plugins.lock.json"
        lock_bytes = lock.read_bytes()
        fixture.env.update(FIXTURE_REAL_PLANNER=str(PLANNER), FIXTURE_CHECKOUT=str(fixture.checkout), FIXTURE_NEW=new)
        planner = self.install_fixture_command("planner", '''
if [[ $1 == plugin-update && $2 == validate-platform ]]; then
  [[ $(git -C "$FIXTURE_CHECKOUT" rev-parse HEAD) == "$FIXTURE_NEW" ]]
  kill -s "$FIXTURE_SIGNAL" "$FIXTURE_MANAGE_PID"
fi
exec "$FIXTURE_REAL_PLANNER" "$@"
''')
        fixture.env["OMARCHY_BLOOD_PLAN"] = str(planner)
        result = self.invoke_with_signal(signal, "update", "--yes", "--no-system", "--no-secrets")
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertIn(f"Changes for {PLUGIN_ID}:\n", result.stdout)
        self.assertEqual(lock.read_bytes(), lock_bytes)
        self.assertEqual(fixture.git("rev-parse", "HEAD"), old)
        self.assertEqual(fixture.git("status", "--porcelain"), "")
        self.assert_mutation_lock_released()

    def test_sigint_during_update_recovers_checkout_and_lock(self):
        self.assert_interrupt_during_update("INT", 130)

    def test_sigterm_during_update_recovers_checkout_and_lock(self):
        self.assert_interrupt_during_update("TERM", 143)

    def test_clone_preserves_dangling_symlink_created_during_clone(self):
        fixture = self.blood
        fixture.publish_fixture_plugin("changed", seed_checkout=False)
        fixture.env.pop("OMARCHY_BLOOD_FIXTURE_ROOT")
        fixture.env.update(FIXTURE_REAL_GIT=shutil.which("git"), FIXTURE_CHECKOUT=str(fixture.checkout))
        fixture.checkout.parent.mkdir()
        sentinel = fixture.checkout.parent / f".restore-{PLUGIN_ID}.unowned"
        sentinel.mkdir()
        self.install_fixture_command("git", '''
"$FIXTURE_REAL_GIT" "$@"
if [[ ${1-} == clone ]]; then ln -s missing "$FIXTURE_CHECKOUT"; fi
''')
        status, out, err = fixture.invoke("restore")
        self.assertEqual((status, out), (1, ""))
        self.assertIn(f"plugin path appeared during clone: <fixture>/home/.config/omarchy/plugins/{PLUGIN_ID}", err)
        self.assertEqual(fixture.checkout.readlink(), Path("missing"))
        self.assertEqual(list(fixture.checkout.parent.glob(f".restore-{PLUGIN_ID}.*")), [sentinel])
        self.assertFalse(fixture.target.exists())

    def test_clone_publish_does_not_replace_directory_created_after_final_probe(self):
        fixture = self.blood
        fixture.publish_fixture_plugin("changed", seed_checkout=False)
        fixture.env.pop("OMARCHY_BLOOD_FIXTURE_ROOT")
        fixture.env.update(FIXTURE_REAL_MV=shutil.which("mv"), FIXTURE_CHECKOUT=str(fixture.checkout))
        self.install_fixture_command("mv", '''
if [[ ${@: -1} == "$FIXTURE_CHECKOUT" ]]; then mkdir -m 0705 "$FIXTURE_CHECKOUT"; fi
exec "$FIXTURE_REAL_MV" "$@"
''')
        status, out, err = fixture.invoke("restore")
        self.assertEqual((status, out), (1, ""))
        self.assertIn(f"plugin path appeared during clone: <fixture>/home/.config/omarchy/plugins/{PLUGIN_ID}", err)
        self.assertEqual(fixture.checkout.stat().st_mode & 0o777, 0o705)
        self.assertEqual(list(fixture.checkout.iterdir()), [])
        self.assertEqual(list(fixture.checkout.parent.glob(f".restore-{PLUGIN_ID}.*")), [])

    def test_existing_symlinked_checkout_still_follows_production_bash_rules(self):
        for fixture in (self.bash, self.blood):
            _, new, _ = fixture.publish_fixture_plugin("changed")
            fixture.env.pop("OMARCHY_BLOOD_FIXTURE_ROOT")
            actual = fixture.root / "linked-checkout"
            fixture.checkout.rename(actual)
            fixture.checkout.symlink_to(actual)
            status, out, err = fixture.invoke("update", "--yes")
            self.assertEqual(status, 0, err)
            self.assertIn(f"update: advanced {PLUGIN_ID} to {new[:12]}", out)
            self.assertTrue(fixture.checkout.is_symlink())
            self.assertEqual(fixture.git("rev-parse", "HEAD"), new)

    def test_system_validator_failure_rolls_back_without_lock_or_restart(self):
        expected = None
        for fixture in (self.bash, self.blood):
            old, _, _ = fixture.publish_fixture_plugin("changed")
            fixture.env.pop("OMARCHY_BLOOD_FIXTURE_ROOT")
            bin_dir = fixture.root / "commands"
            bin_dir.mkdir()
            effects = fixture.root / "effects"
            fixture.env.update(PATH=f"{bin_dir}:{fixture.env['PATH']}", EFFECT_LOG=str(effects))
            scripts = {
                "omarchy-hyprland-session-locked": 'echo lock-check >> "$EFFECT_LOG"\nexit 1',
                "omarchy": 'echo "$*" >> "$EFFECT_LOG"\necho fixture-validation-failed >&2\nexit 12',
            }
            for name, body in scripts.items():
                command = bin_dir / name
                command.write_text(f"#!/bin/sh\n{body}\n")
                command.chmod(0o755)
            result = subprocess.run(
                [fixture.command, "update", "--yes", "--no-secrets"],
                env=fixture.env, cwd=fixture.home, capture_output=True, text=True, timeout=15,
            )
            diagnostic = f"manage: updated plugin failed Omarchy validation: {PLUGIN_ID}\n"
            self.assertEqual(result.returncode, 1)
            self.assertIn(diagnostic, result.stderr)
            notice, found, stderr = result.stderr.partition("\n")
            self.assertTrue(found)
            if fixture is self.bash:
                self.assertEqual(notice, "manage: selected Bash engine")
                expected = (result.stdout, stderr)
            else:
                self.assertIn("selected Blood engine", notice)
                self.assertEqual((result.stdout, stderr), expected)
            self.assertEqual(fixture.git("rev-parse", "HEAD"), old)
            lock = json.loads((fixture.module / "plugins.lock.json").read_text())
            self.assertEqual(lock["plugins"][0]["revision"], old)
            self.assertEqual(effects.read_text().splitlines(), [
                "lock-check", "lock-check", f"plugin validate {fixture.checkout}",
            ])


if __name__ == "__main__":
    unittest.main()
