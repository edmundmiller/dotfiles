import os
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class SshQuietHoursTests(unittest.TestCase):
    def test_install_preserves_existing_config_and_does_not_rewrite_managed_links(self):
        installer = ROOT / "config/ssh/install-quiet-hours.sh"
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            config = home / ".ssh/config"
            config.parent.mkdir()
            original = 'Host existing-host\n    User preserved-user\n'
            config.write_text(original)
            for _ in range(2):
                subprocess.run(
                    ["bash", str(installer)],
                    env={**os.environ, "HOME": directory},
                    check=True,
                )
                self.assertEqual(
                    config.read_text(),
                    'Include ~/.ssh/1password-quiet-hours.conf\n\n' + original,
                )
            self.assertEqual(config.stat().st_mode & 0o777, 0o600)
            config.unlink()
            managed = home / "managed-config"
            managed.write_text(original)
            config.symlink_to(managed)
            subprocess.run(
                ["bash", str(installer)],
                env={**os.environ, "HOME": directory},
                check=True,
            )
            self.assertTrue(config.is_symlink())
            self.assertEqual(managed.read_text(), original)

    def test_agent_is_quiet_at_night_with_daytime_and_explicit_overrides(self):
        ssh = shutil.which("ssh")
        self.assertIsNotNone(ssh, "ssh is required to check its effective configuration")
        policy = ROOT / "config/ssh/1password-quiet-hours.conf"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "ssh_config"
            config.write_text(
                f'Include "{policy}"\n'
                'Host *\n'
                '    IdentityAgent /tmp/daytime-agent.sock\n'
                'Host quiet-hours-test\n'
                '    User preserved-user\n'
            )
            for hour, expected in [
                ("00", "none"),
                ("07", "none"),
                ("08", "/tmp/daytime-agent.sock"),
                ("21", "/tmp/daytime-agent.sock"),
                ("22", "none"),
                ("23", "none"),
            ]:
                for override in (False, True):
                    with self.subTest(hour=hour, override=override):
                        args = [ssh, "-G", "-F", str(config), "-oBatchMode=yes"]
                        if override:
                            args.append("-oIdentityAgent=/tmp/intentional-agent.sock")
                        result = subprocess.run(
                            [*args, "quiet-hours-test"],
                            env={
                                **os.environ,
                                "TZ": f"UTC{datetime.now(timezone.utc).hour - int(hour):+d}",
                            },
                            capture_output=True,
                            text=True,
                            check=True,
                        )
                        values = dict(line.split(" ", 1) for line in result.stdout.splitlines())
                        self.assertEqual(
                            values["identityagent"],
                            "/tmp/intentional-agent.sock" if override else expected,
                        )
                        self.assertEqual(values["user"], "preserved-user")


if __name__ == "__main__":
    unittest.main()
