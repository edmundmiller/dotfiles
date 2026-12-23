"""Exercise startup admission without HA, credentials, or service calls."""

import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

GUARD = Path(sys.argv.pop(1)).resolve()
JQ = sys.argv.pop(1)
RETIREMENT = Path(sys.argv.pop(1)).resolve()
FILES = (
    "configuration.yaml", "ui-lovelace.yaml", "devices.yaml",
    "blueprints/automation/media_idle_auto_off.yaml",
    "blueprints/automation/toggle_routine.yaml",
)


class HandoffTest(unittest.TestCase):
    def test_only_complete_external_links_admit_startup_and_nothing_is_rewritten(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "hass"
            state = root / "state"
            release = state / "releases" / "baseline"
            config.mkdir()
            release.mkdir(parents=True)

            def admitted():
                return subprocess.run(
                    ["bash", str(GUARD), str(config), str(state), JQ],
                    capture_output=True, check=False,
                ).returncode == 0

            self.assertFalse(admitted())
            (state / "current").symlink_to(release)
            for file in FILES:
                target = release / file
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(file)
                link = config / file
                link.parent.mkdir(parents=True, exist_ok=True)
                link.symlink_to(state / "current" / file)
            self.assertFalse(admitted())
            receipt = state / "handoff.json"
            receipt.write_text(json.dumps({
                "version": 1, "phase": "adopted-awaiting-native-retirement",
                "backup": {"restoreVerified": True, "recorderArchiveReadable": True},
            }))
            self.assertFalse(admitted())
            resource = state / ".alchemy/state/home-assistant/household/nuc-configuration.json"
            resource.parent.mkdir(parents=True)
            owned = {"status": "updated", "fqn": "nuc-configuration", "logicalId": "nuc-configuration",
                     "resourceType": "HomeAssistant.Configuration", "props": {"host": "nuc"},
                     "attr": {"host": "nuc"}}
            resource.write_text(json.dumps(owned))
            self.assertTrue(admitted())
            for change in ({"status": "updating"}, {"resourceType": "Other"}, {"attr": {"host": "other"}}):
                resource.write_text(json.dumps({**owned, **change}))
                self.assertFalse(admitted())
            resource.write_text(json.dumps(owned))
            good_receipt = receipt.read_text()
            receipt.write_text('{"version":1,"phase":"rolled-back-native-links"}')
            self.assertFalse(admitted())
            receipt.write_text(good_receipt)
            # A provider-initiated restart occurs with an activation receipt.
            (state / "pending.json").write_text('{"phase":"activation"}')
            updating = {**owned, "status": "updating", "old": {"attr": owned["attr"]}}
            updating.pop("attr")
            resource.write_text(json.dumps(updating))
            self.assertTrue(admitted())
            resource.write_text(json.dumps({**updating, "adopting": True}))
            self.assertFalse(admitted())
            resource.write_text(json.dumps(owned))
            link = config / "configuration.yaml"
            link.unlink()
            link.symlink_to("/etc/home-assistant/configuration.yaml")
            self.assertFalse(admitted())
            self.assertEqual(str(link.readlink()), "/etc/home-assistant/configuration.yaml")
            link.unlink()
            link.write_text("not externally owned")
            self.assertFalse(admitted())
            self.assertEqual(link.read_text(), "not externally owned")
            link.unlink()
            link.symlink_to(state / "current" / "configuration.yaml")
            (release / FILES[-1]).unlink()
            self.assertFalse(admitted())
            self.assertEqual((release / "configuration.yaml").read_text(), "configuration.yaml")
            (release / FILES[-1]).write_text(FILES[-1])

            # Exercise the protected switch's real custody/recovery boundary.
            baseline = {"managed": {}, "ui": {}}
            for file in FILES:
                baseline["managed"][file] = {"sha256": hashlib.sha256((config / file).read_bytes()).hexdigest()}
            for file in ("automations.yaml", "scripts.yaml", "scenes.yaml"):
                (config / file).write_text(file)
                baseline["ui"][file] = hashlib.sha256((config / file).read_bytes()).hexdigest()
            receipt.write_text(json.dumps({**json.loads(good_receipt), "baseline": baseline}))
            fences = root / "fences"
            writers = ("hass-reload-config", "hass-sweep-unmanaged", "hass-apply-devices")
            for writer in writers:
                fence = fences / (writer + ".service.d/family-ops-handoff.conf")
                fence.parent.mkdir(parents=True)
                fence.write_text("[Unit]\nConditionPathExists=/run/family-ops-ha-native-writer-enabled\n")
            system = root / "system"
            (system / "etc/systemd/system").mkdir(parents=True)
            tools = root / "bin"
            tools.mkdir()
            systemctl = tools / "systemctl"
            shell = shutil.which("bash")
            systemctl.write_text(f"#!{shell}\necho inactive\n")
            systemctl.chmod(0o755)
            admission = tools / "admission"
            admission.write_text(f"#!{shell}\nexec " + shlex.join([
                shell, str(GUARD), str(config), str(state), JQ,
            ]) + "\n")
            admission.chmod(0o755)

            def retire(phase):
                return subprocess.run([
                    shell, str(RETIREMENT), phase, str(config), str(state), str(admission), str(system), str(fences),
                ], capture_output=True, env={**os.environ, "PATH": os.pathsep.join([
                    str(tools), str(Path(JQ).parent), os.environ["PATH"],
                ])}).returncode == 0

            self.assertTrue(retire("check"))
            self.assertTrue(retire("verify"))
            native = root / "native.yaml"
            native.write_bytes(link.read_bytes())
            link.unlink()
            link.symlink_to(native)
            self.assertFalse(retire("check"))
            self.assertTrue(retire("restore-links"))
            self.assertEqual(link.readlink(), state / "current/configuration.yaml")
            self.assertEqual(link.read_bytes(), native.read_bytes())
            (config / "automations.yaml").write_text("changed UI")
            self.assertFalse(retire("verify"))
            self.assertFalse(retire("restore-links"))
            (config / "automations.yaml").write_text("automations.yaml")
            systemctl.write_text(f"#!{shell}\necho active\n")
            self.assertFalse(retire("check"))
            systemctl.write_text(f"#!{shell}\necho inactive\n")
            (system / "etc/systemd/system/hass-reload-config.service").touch()
            self.assertFalse(retire("verify"))
            (fences / (writers[-1] + ".service.d/family-ops-handoff.conf")).unlink()
            self.assertFalse(retire("restore-links"))


if __name__ == "__main__":
    unittest.main()
