import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "hosts/meshify/omarchy"
THREAD = "T-12345678-1234-1234-1234-123456789abc"
OPEN_AND_FOCUS = [
    f"amp://open?url=https%3A%2F%2Fampcode.com%2Fthreads%2F{THREAD}",
    "focus",
]


@unittest.skipUnless(Path("/usr/bin/omarchy-agent").exists(), "needs Omarchy")
class AmpActionsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        dispatch = self.home / ".local/state/omarchy/agent-accounts/bin"
        dispatch.mkdir(parents=True)
        for entry in json.loads((MODULE / "manifest.json").read_text())["files"]:
            target = self.home / entry["target"]
            if target.parent == dispatch:
                target.symlink_to(MODULE / entry["source"])
        self.env = dict(
            os.environ,
            HOME=str(self.home),
            PATH=f"{dispatch}:{self.home}:/usr/bin",
            OMARCHY_PATH="/usr/share/omarchy",
        )
        self.stub("omarchy-default-agent", "echo amp")
        self.stub("hyprctl", 'echo \'[{"class":"amp-desktop","mapped":true}]\'')
        self.stub(
            "omarchy-hyprland-focus-app",
            "[[ amp-desktop =~ $1 && ! other-amp-desktop =~ $1 && ! amp-desktop-helper =~ $1 ]] && echo focus",
        )
        self.stub("xdg-open", 'echo "$1"')
        self.stub("notify-send", "echo failed")
        self.stub(
            ".amp/bin/amp",
            f'''printf '%s\\0' "$@" > "$HOME/args"
if [[ $1 == threads ]]; then
  echo https://ampcode.com/threads/{THREAD}
else
  echo '{{"type":"system","subtype":"init","session_id":"{THREAD}"}}'
  echo '{{"type":"result"}}'
fi''',
        )

    def stub(self, name, body):
        path = self.home / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"#!/bin/bash\n{body}\n")
        path.chmod(0o755)

    def test_actions(self):
        prompt = 'A literal "quote"\n$(echo wrong) --agent codex'
        for command, expected in [
            (["omarchy", "agent"], None),
            (["omarchy-agent", "--agent", "amp", "--app-id=org.omarchy.amp"], None),
            (["omarchy-agent-prompt", "--inline", prompt], prompt),
            (["omarchy", "agent", "make", "game"], "omarchy-make-game"),
            (["omarchy-agent-crash", "12345", "example"], "omarchy-diagnose-crash"),
            *[
                (["omarchy-agent-make", kind], f"omarchy-make-{kind}")
                for kind in ("game", "plugin", "app", "theme")
            ],
        ]:
            with self.subTest(command=command):
                (self.home / "args").unlink(missing_ok=True)
                result = subprocess.run(
                    command,
                    env=self.env,
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=True,
                )
                args = (self.home / "args").read_text().split("\0")[:-1]
                self.assertEqual(
                    args[args.index("--executor") + 1], "runner:meshify-amp-app"
                )
                if expected is None:
                    self.assertEqual(args[:2], ["threads", "new"])
                    self.assertEqual(result.stdout.splitlines(), OPEN_AND_FOCUS)
                else:
                    self.assertEqual(result.stdout, "")
                    self.assertIn("--no-archive-after-execute", args)
                    self.assertIn(expected, args[args.index("--execute") + 1])

    def test_game_help_never_starts_amp(self):
        for flag in ("--help", "-h"):
            with self.subTest(flag=flag):
                (self.home / "args").unlink(missing_ok=True)
                result = subprocess.run(
                    ["omarchy", "agent", "make", "game", flag],
                    env=self.env,
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=True,
                )
                self.assertFalse((self.home / "args").exists())
                self.assertIn("Usage:", result.stdout)

    def test_tray_only_opens_and_focuses_prompted_thread(self):
        self.stub(
            "hyprctl",
            'echo \'[{"class":"amp-desktop","mapped":false},{"class":"other","mapped":true}]\'',
        )
        result = subprocess.run(
            ["omarchy-agent", "--pick", "--prompt", "example"],
            env=self.env,
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
        self.assertEqual(result.stdout.splitlines(), OPEN_AND_FOCUS)

    def test_missing_thread_does_not_open_desktop(self):
        self.stub(".amp/bin/amp", 'echo \'{"type":"result"}\'')
        result = subprocess.run(
            ["omarchy-agent", "--prompt", "example"],
            env=self.env,
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "failed")


if __name__ == "__main__":
    unittest.main()
