"""Agent-state folding and badge parsing for config/streamdeck/neo.py."""

import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("neo", Path(__file__).parent.parent / "config/streamdeck/neo.py")
neo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(neo)


def changed(block, rid, state, at):
    return {"type": "session_event", "payload": {"session_id": "s", "event": {"type": "block_event", "payload": {
        "block_id": block, "name": "program_status_changed",
        "payload": {"id": rid, "record": {"state": state, "updated_at": at}}}}}}


def removed(block, *ids):
    return {"type": "session_event", "payload": {"session_id": "s", "event": {"type": "block_event", "payload": {
        "block_id": block, "name": "program_status_removed", "payload": {"ids": list(ids)}}}}}


class AgentState(unittest.TestCase):
    def test_blocked_wins_and_oldest_first(self):
        st = {}
        for ev in [
            changed("b1", "", "blocked", "2026-12-15T10:05"),
            changed("b2", "", "blocked", "2026-12-15T10:01"),
            changed("b3", "", "done", "2026-12-15T10:02"),
            changed("b3", "sub", "blocked", "2026-12-15T10:03"),  # a blocked child outranks done
            changed("b4", "", "working", "2026-12-15T10:00"),
            {"type": "client_joined", "payload": {}},
        ]:
            neo.apply_event(st, ev)
        self.assertEqual(neo.summarize(st), {"blocked": ["b2", "b3", "b1"], "done": []})

    def test_removed_clears_block(self):
        st = {}
        neo.apply_event(st, changed("b1", "x", "done", "t"))
        self.assertEqual(neo.summarize(st)["done"], ["b1"])
        neo.apply_event(st, removed("b1", "x"))
        self.assertEqual(st, {})

    def test_records_session_for_focus(self):
        st, sessions = {}, {}
        neo.apply_event(st, changed("b1", "", "blocked", "t"), sessions)
        self.assertEqual(sessions, {"b1": "s"})

    def test_working_over_done_hides_block(self):
        st = {}
        neo.apply_event(st, changed("b1", "", "done", "t1"))
        neo.apply_event(st, changed("b1", "", "working", "t2"))
        self.assertEqual(neo.summarize(st), {"blocked": [], "done": []})


class Badge(unittest.TestCase):
    def test_count_and_absent(self):
        self.assertEqual(neo.parse_badge('"StatusLabel"={ "label"="12" }'), "12")
        self.assertEqual(neo.parse_badge("[ NULL ]  ASN:0x0-0x22022:"), "")


class Render(unittest.TestCase):
    def test_sizes(self):
        keys, screen = neo.render({"blocked": ["a"], "done": [], "slack": "3", "muted": True, "busy": False})
        self.assertEqual([k.size for k in keys], [(96, 96)] * 8)
        self.assertEqual(screen.size, (248, 58))


if __name__ == "__main__":
    unittest.main()
