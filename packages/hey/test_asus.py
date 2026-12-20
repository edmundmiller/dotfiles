"""Exercise hey asus with a simulated panel, never the developer's display."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parent


class AsusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get("HEY_TEST_TASK_BINARY"):
            cls.binary = Path(os.environ["HEY_TEST_TASK_BINARY"]).with_name("desktop")
            return
        build = tempfile.TemporaryDirectory()
        cls.addClassCleanup(build.cleanup)
        cls.binary = Path(build.name) / "desktop"
        subprocess.run(
            ["bash", SOURCE / "build", cls.binary, "/unused/mise", "desktop-main.bend"],
            check=True,
        )

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.writes = self.root / "writes"
        for tool, script in {
            "hyprctl": """
if [ -f reconnect ]; then rm reconnect; exec sleep 10; fi
mode=3840x2160@240.02Hz
if [ -f fast ]; then mode=1920x1080@480.00Hz; fi
printf '[{"model":"XG32UCWMG","name":"DP-3","width":1920,"height":1080,"refreshRate":239.989,"dpmsStatus":true,"availableModes":["%s"]}]' "$mode"
""",
            "ddcutil": """
test "$1 $2" = '--model XG32UCWMG' || exit 1
shift 2
if [ "$1 $2" = 'getvcp 60' ]; then cat input; exit; fi
if [ "$1 $2" = 'getvcp 10' ]; then echo 'VCP 10 C 10 100'; exit; fi
if [ "$1 $2" = 'getvcp 12' ]; then echo 'VCP 12 C 80 100'; exit; fi
if [ "$1" = getvcp ]; then cat reply; exit; fi
echo "$*" >>writes
case "$*" in
  'setvcp 60 18 --noverify'|'setvcp 10 10 --verify') exit 0 ;;
  'setvcp FD 26985 --noverify') touch fast ;;
  'setvcp FD 26729 --noverify') rm fast; touch reconnect ;;
  *) exit 1 ;;
esac
""",
        }.items():
            path = self.root / tool
            path.write_text("#!/bin/sh\nset -eu\n" + script)
            path.chmod(0o755)

    def run_cli(self, *args):
        return subprocess.run(
            [self.binary, "asus", *args],
            cwd=self.root,
            env={
                **os.environ,
                "PATH": f"{self.root}:{os.environ['PATH']}",
                "XDG_RUNTIME_DIR": str(self.root),
                "HYPRLAND_INSTANCE_SIGNATURE": "test",
            },
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )

    def test_status_and_controls_when_a_game_selects_1080p(self):
        (self.root / "input").write_text("VCP 60 SNC x0f")
        status = self.run_cli()
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertEqual(
            status.stdout.splitlines(),
            [
                "XG32UCWMG DP-3: 1920×1080 @ 239.99 Hz",
                "Frame Rate Boost: off",
                "Brightness: 10",
                "Contrast: 80",
                "Input: dp",
            ],
        )
        for args in [("boost", "recover"), ("brightness", "10"), ("input", "hdmi2")]:
            result = self.run_cli(*args)
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.writes.read_text().splitlines(),
            ["setvcp 10 10 --verify", "setvcp 60 18 --noverify"],
        )

    def test_boost_preserves_other_flags_and_skips_repeated_requests(self):
        for target, high in [("on", "68"), ("on", "69"), ("off", "69")]:
            (self.root / "reply").write_text(
                "(flock_lock_by_fd              ) Flock diagnostics:\n"
                "Discarding cached sleep adjustment data for bus /dev/i2c-5. EDID has changed.\n"
                f"VCP FD CNC x69 xf9 x{high} x69"
            )
            result = self.run_cli("boost", target)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(f"Frame Rate Boost: {target}", result.stdout)
        self.assertEqual(
            self.writes.read_text().splitlines(),
            ["setvcp FD 26985 --noverify", "setvcp FD 26729 --noverify"],
        )

    def test_recovery_respects_manual_boost_until_native_mode_returns(self):
        def run(target):
            result = self.run_cli("boost", target)
            self.assertEqual(result.returncode, 0, result.stderr)

        (self.root / "reply").write_text("VCP FD CNC x69 xf9 x68 x69")
        run("on")
        (self.root / "reply").write_text("VCP FD CNC x69 xf9 x69 x69")
        run("recover")
        (self.root / "fast").unlink()
        run("recover")
        (self.root / "fast").touch()
        (self.root / "input").write_text("VCP 60 SNC x11")
        run("recover")
        self.assertTrue((self.root / "fast").exists())
        (self.root / "input").write_text("VCP 60 SNC x0f")
        run("recover")
        self.assertFalse((self.root / "fast").exists())

    def test_refuses_ambiguous_and_unsupported_writes(self):
        for reply in [
            "VCP FD CNC x69 xf9 x69 x69",
            "VCP FD CNC x68 xf9 x68 x69",
            "VCP FD CNC x69 xf9 x69 x69\nVCP FD CNC x69 xf9 x68 x69",
            "VCP FD ERR",
        ]:
            (self.root / "reply").write_text(reply)
            self.assertNotEqual(self.run_cli("boost", "on").returncode, 0)
        self.assertNotEqual(self.run_cli("brightness", "101").returncode, 0)
        self.assertFalse(self.writes.exists())
