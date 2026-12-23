import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

OMARCHY = Path(__file__).resolve().parents[1] / "hosts/meshify/omarchy"


@unittest.skipUnless(
    Path("/usr/share/omarchy/bin/omarchy-hyprland-session-locked").exists()
    and shutil.which("ssh"),
    "Requires Omarchy and OpenSSH",
)
class MeshifySshTest(unittest.TestCase):
    def test_background_ssh_without_desktop_environment(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "config"
            config.write_text(
                (OMARCHY / "config/ssh/config")
                .read_text()
                .replace("%d/.local/bin", str(OMARCHY / "local/bin"))
            )
            hyprctl = Path(tmp) / "hyprctl"
            hyprctl.write_text(
                """#!/bin/sh
test -n "$XDG_RUNTIME_DIR" || exit 1
if [ "$2" = instances ]; then
    echo '[{"instance":"desktop"}]'
elif [ "$2" = monitors ] && [ "$HYPRLAND_INSTANCE_SIGNATURE" = desktop ]; then
    printf '[{"solitaryBlockedBy":["%s"]}]' "$BLOCKER"
fi
"""
            )
            hyprctl.chmod(0o755)
            for blocker, host, disabled in [
                ("LOCK", "github.com", True),
                ("FULLSCREEN", "github.com", False),
                ("WORKSPACE", "github.com", False),
                ("FULLSCREEN", "blip-mac", True),
            ]:
                with self.subTest(blocker=blocker, host=host):
                    output = subprocess.check_output(
                        ["ssh", "-G", "-T", "-F", config, host],
                        env={"PATH": f"{tmp}:{os.environ['PATH']}", "BLOCKER": blocker},
                        text=True,
                    )
                    self.assertIn(
                        "batchmode yes" if disabled else "batchmode no", output
                    )
                    self.assertIn(
                        "identityagent none" if disabled else "/.1password/agent.sock",
                        output,
                    )
