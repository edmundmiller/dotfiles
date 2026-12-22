"""Exercise the review bridge without submitting anything to a real Pi editor."""

import unittest
from unittest.mock import patch

import bridge


class ReviewMapTest(unittest.TestCase):
    def setUp(self):
        self.request = dict(action="open", pi="block:pi", pid=71, hunk="block:hunk")
        self.session = dict(
            sessionId="93d7b18c-2097-4b7b-8e3e-11592bd780ab",
            files=[{"path": "app.ts"}],
            snapshot={"state": {"liveCommentCount": 2, "reviewNoteCount": 0}},
        )

    def command(self, *args, data=None):
        if args[0] == "git":
            return "9\t2\tapp.ts\0" + "4\t0\tother.ts\0"
        self.fail(f"Unexpected command: {args}")

    def request_map(self, **changes):
        with (
            patch.object(bridge, "run", self.command),
            patch.object(
                bridge, "hunk_session", return_value=(self.session, "window:1")
            ),
        ):
            return bridge.handle({**self.request, **changes})

    def test_preserve_notes_and_reject_stale_selection(self):
        with self.assertRaisesRegex(ValueError, "Open notes"):
            self.request_map(action="open", paths=["other.ts"])
        with self.assertRaisesRegex(ValueError, "Selection changed"):
            self.request_map(action="open", paths=["*.ts"])
