import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "config/rex/hooks/agent-status.sh"

FAKE_REX = """#!/bin/sh
if [ "$1 $2" = "window inspect" ]; then
  printf '{\\n  "window_id": "window:1",\\n  "label": "%s",\\n  "layers": [{"blocks": [{"label": "shell"}]}]\\n}\\n' "$FAKE_LABEL"
else
  printf '%s\\n' "$*" >>"$REX_LOG"
fi
"""


class RexTabLabelTest(unittest.TestCase):
    def run_hook(self, label, transcript_lines, agent="claude", state="done"):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            for name, body in {"rex": FAKE_REX, "ps": "#!/bin/sh\n"}.items():
                (tmp / name).write_text(body)
                (tmp / name).chmod(0o755)
            transcript = tmp / "t.jsonl"
            transcript.write_text("".join(json.dumps(line) + "\n" for line in transcript_lines))
            log = tmp / "rex.log"
            env = dict(os.environ, PATH=f"{tmp}:{os.environ['PATH']}", REX_BLOCK="block:1",
                       REX_LOG=str(log), FAKE_LABEL=label)
            subprocess.run(["sh", str(SCRIPT), agent, state], input=json.dumps({"transcript_path": str(transcript)}),
                           text=True, env=env, check=True, timeout=10)
            return log.read_text() if log.exists() else ""

    ai = {"type": "ai-title", "aiTitle": "Hex pedal Google Meet mute"}

    def test_default_label_takes_the_ai_title(self):
        self.assertEqual(self.run_hook("Window 86793056", [self.ai]), "window rename -- Hex pedal Google Meet mute\n")

    def test_custom_title_beats_ai_title(self):
        custom = {"type": "custom-title", "customTitle": "Pedal mute"}
        self.assertEqual(self.run_hook("", [self.ai, custom, self.ai]), "window rename -- Pedal mute\n")

    def test_label_set_from_an_older_title_follows_the_new_one(self):
        new = {"type": "ai-title", "aiTitle": "Pedal and busylight"}
        self.assertEqual(self.run_hook("Hex pedal Google Meet mute", [self.ai, new]), "window rename -- Pedal and busylight\n")

    def test_a_label_someone_chose_is_kept(self):
        self.assertEqual(self.run_hook("pedal-meet-mute", [self.ai]), "")

    def test_only_claude_stop_renames(self):
        self.assertEqual(self.run_hook("Window 1", [self.ai], state="working"), "")
        self.assertEqual(self.run_hook("Window 1", [self.ai], agent="codex"), "")

    def test_no_title_yet_leaves_the_label(self):
        self.assertEqual(self.run_hook("Window 1", [{"type": "user"}]), "")


if __name__ == "__main__":
    unittest.main()
