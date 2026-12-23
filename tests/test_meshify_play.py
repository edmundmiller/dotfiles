import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ACTION = Path(__file__).resolve().parents[1] / "bin/hey.d/meshify/play"
DISPATCH = (
    Path(__file__).resolve().parents[1]
    / "hosts/meshify/omarchy/local/bin/meshify-play-dispatch"
)


class MeshifyPlayTests(unittest.TestCase):
    def test_wake_wait_launch_and_failure_outcomes(self):
        for scenario, success, launched in [
            ("ready", True, True),
            ("warming", True, True),
            ("late-ready", True, True),
            ("last-moment", True, True),
            ("too-late", False, False),
            ("offline", False, False),
            ("denied", False, False),
            ("launch-failed", False, True),
            ("wrong-host", False, False),
        ]:
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                tools = root / "bin"
                tools.mkdir()
                (root / "clock").write_text("0\n")
                commands = {
                    "hostname": 'echo "${TEST_HOST:-nuc}"',
                    "wake-meshify": 'touch "$TEST_STATE/wake"',
                    "timeout": 'shift; exec "$@"',
                    "date": '[[ $1 == +%s ]]; cat "$TEST_STATE/clock"',
                    "sleep": 'echo "$(( $(<"$TEST_STATE/clock") + $1 ))" > "$TEST_STATE/clock"',
                    "ssh": """
[[ ${*: -2:1} == edmundmiller@100.81.11.67 ]] || exit 2
[[ $* == *-oBatchMode=yes* && $* == *-oIdentityAgent=none* ]] || exit 2
[[ $* == *-oStrictHostKeyChecking=yes* && $* == *meshify_play_ed25519* ]] || exit 2
if [[ ${*: -1} == check ]]; then
  count=0
  [[ ! -e $TEST_STATE/checks ]] || count=$(<"$TEST_STATE/checks")
  count=$((count + 1))
  echo "$count" > "$TEST_STATE/checks"
  case "$TEST_SCENARIO" in
    denied) echo 'Permission denied (publickey).' >&2; exit 255 ;;
    offline) exit 255 ;;
    warming) ((count >= 3)) || exit 1 ;;
    late-ready) (( $(<"$TEST_STATE/clock") >= 120 )) || exit 1 ;;
    last-moment) (( $(<"$TEST_STATE/clock") >= 298 )) || exit 1 ;;
    too-late) (( $(<"$TEST_STATE/clock") >= 300 )) || exit 1 ;;
  esac
else
  touch "$TEST_STATE/launch"
  [[ $TEST_SCENARIO != launch-failed ]] || exit 1
fi
""",
                }
                for name, body in commands.items():
                    command = tools / name
                    command.write_text("#!/usr/bin/env bash\nset -e\n" + body + "\n")
                    command.chmod(0o755)
                env = os.environ | {
                    "PATH": f"{tools}:{os.environ['PATH']}",
                    "TEST_STATE": str(root),
                    "TEST_SCENARIO": scenario,
                    "TEST_HOST": "meshify" if scenario == "wrong-host" else "nuc",
                }
                result = subprocess.run(
                    ["bash", str(ACTION)],
                    env=env,
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                self.assertEqual(
                    result.returncode == 0, success, result.stdout + result.stderr
                )
                self.assertEqual((root / "wake").exists(), scenario != "wrong-host")
                self.assertEqual((root / "launch").exists(), launched)
                self.assertEqual("Rocket League is running." in result.stdout, success)
                if scenario == "warming":
                    self.assertEqual((root / "checks").read_text().strip(), "3")
                if scenario in ("late-ready", "last-moment", "too-late", "offline"):
                    self.assertEqual(
                        int((root / "clock").read_text()),
                        {"late-ready": 120, "last-moment": 298}.get(scenario, 300),
                    )
                if scenario == "denied":
                    self.assertIn("rejected the dedicated SSH identity", result.stderr)
                    self.assertEqual((root / "checks").read_text().strip(), "1")

    def test_remote_dispatch_only_accepts_exact_verbs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            cat = root / "cat"
            cat.write_text('#!/bin/bash\nprintf "%s\\n" "$@"\n')
            cat.chmod(0o755)
            systemctl = root / "systemctl"
            systemctl.write_text(
                "#!/usr/bin/env bash\n"
                'printf "%s\\0" "$@" >> "$TEST_STATE/dispatch-args"\n'
                '[[ $* != *"$TEST_INACTIVE"* ]]\n'
            )
            systemctl.chmod(0o755)
            for verb, inactive, expected in [
                ("check", "missing.target", 0),
                ("check", "graphical-session.target", 1),
                ("check", "wayland-wm-app-daemon.service", 1),
                ("start", "missing.target", 0),
                ("start", "rocket-league-ready.service", 1),
                ("standby", "missing.target", 0),
                ("standby /etc/passwd", "missing.target", 64),
                ("true", "missing.target", 64),
                (f"start; touch {root / 'injected'}", "missing.target", 64),
                ("", "missing.target", 64),
            ]:
                with self.subTest(verb=verb, inactive=inactive):
                    arguments = root / "dispatch-args"
                    arguments.unlink(missing_ok=True)
                    result = subprocess.run(
                        ["bash", str(DISPATCH)],
                        env=os.environ
                        | {
                            "PATH": f"{root}:{os.environ['PATH']}",
                            "SSH_ORIGINAL_COMMAND": verb,
                            "TEST_INACTIVE": inactive,
                            "TEST_STATE": str(root),
                        },
                        check=False,
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(result.returncode, expected, result.stderr)
                    self.assertFalse((root / "injected").exists())
                    if verb == "start":
                        self.assertEqual(
                            arguments.read_bytes().split(b"\0")[:-1],
                            [b"--user", b"start", b"rocket-league-ready.service"],
                        )
                    elif verb != "check":
                        self.assertFalse(arguments.exists())
                        if verb == "standby":
                            self.assertEqual(
                                result.stdout,
                                f"/run/user/{os.getuid()}/meshify-standby.json\n",
                            )


if __name__ == "__main__":
    unittest.main()
