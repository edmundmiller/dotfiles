"""Exercise the review bridge without submitting anything to a real Pi editor."""

import json
import unittest
from unittest.mock import patch

import bridge


class ReviewMapTest(unittest.TestCase):
    def setUp(self):
        self.request = dict(action="dispatch", pi="block:pi", pid=71, hunk="block:hunk")
        self.session = dict(
            sessionId="93d7b18c-2097-4b7b-8e3e-11592bd780ab",
            files=[{"path": "app.ts"}],
            snapshot={"state": {"liveCommentCount": 2, "reviewNoteCount": 0}},
        )
        self.notes = [
            {"filePath": "app.ts", "summary": "$HOME;\nDo not paste me", "line": line}
            for line in (3, 8)
        ]
        self.sent = []
        self.state = "done"
        self.pid = 71

    def command(self, *args, data=None):
        if args[0] == "git":
            return "9\t2\tapp.ts\0" + "4\t0\tother.ts\0"
        if args[:4] == (bridge.BIN / "hunk", "session", "comment", "list"):
            self.assertEqual(
                args[4:], (self.session["sessionId"], "--type", "user", "--json")
            )
            return json.dumps({"comments": self.notes})
        if args[0] == bridge.BIN / "rex":
            if args[-2] == "process":
                return json.dumps(
                    {"foreground": dict(pid=self.pid, argv0="pi", cwd=str(bridge.ROOT))}
                )
            if args[-2] == "program_status":
                return json.dumps(
                    {
                        "records": [
                            dict(app="pi", owner={"pid": self.pid}, state=self.state)
                        ]
                    }
                )
            if args[2] == "send":
                self.sent.append((args[3:], data))
                return ""
        self.fail(f"Unexpected command: {args}")

    def request_map(self, **changes):
        with (
            patch.object(bridge, "run", self.command),
            patch.object(
                bridge, "hunk_session", return_value=(self.session, "window:1")
            ),
        ):
            return bridge.handle({**self.request, **changes})

    def test_handoff_is_scoped_deduplicated_and_not_resolution(self):
        first = self.request_map()
        self.assertEqual(first["open"], {"app.ts": 2})
        self.request_map(sent=first["sent"])
        self.assertEqual(len(self.sent), 1)
        args, prompt = self.sent[0]
        self.assertEqual(args, ("-s", "block:pi", "-b", "block:pi", "--submit"))
        self.assertIn(self.session["sessionId"], prompt)
        self.assertNotIn("$HOME", prompt)
        self.notes[0]["summary"] = "Revised request"
        self.request_map(sent=first["sent"])
        self.assertEqual(len(self.sent), 2)
        self.notes.clear()
        self.assertEqual(self.request_map()["open"], {})
        self.assertEqual(len(self.sent), 2)

    def test_busy_or_replaced_pi_does_not_receive_input(self):
        self.state = "working"
        self.assertEqual(self.request_map()["open"], {"app.ts": 2})
        self.state = "idle"
        self.pid = 72
        self.assertIn("pair again", self.request_map()["message"])
        self.assertEqual(self.sent, [])

    def test_preserve_notes_and_reject_stale_selection(self):
        with self.assertRaisesRegex(ValueError, "Open notes"):
            self.request_map(action="open", paths=["other.ts"])
        with self.assertRaisesRegex(ValueError, "Selection changed"):
            self.request_map(action="open", paths=["*.ts"])
