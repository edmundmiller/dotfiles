import json
import unittest
from unittest.mock import patch

import bridge


class InventoryTest(unittest.TestCase):
    def setUp(self):
        self.calls = []

    def command(self, *args):
        self.calls.append(args)
        if args[0] == "whoami":
            return '{"host_id":"local"}'
        if args[0] == "ls":
            return json.dumps(
                {
                    "sessions": [
                        dict(session_id=s, label="shared") for s in ("one", "two")
                    ]
                }
            )
        if args[:2] == ("block", "ls"):
            return json.dumps(
                {
                    "blocks": [
                        dict(
                            block_id=args[3] + host,
                            host_id=host,
                            creator_name="com.superlogical.terminal",
                            placement="placed",
                        )
                        for host in ("local", "remote")
                    ]
                }
            )
        if args[:2] == ("block", "call"):
            self.assertTrue(args[5].endswith("local"))
            return json.dumps(
                {
                    "program_status": dict(
                        records=[
                            dict(app="hey", state="error"),
                            dict(app="pi", state="working", owner=dict(pid=12)),
                        ]
                    ),
                    "process": dict(foreground=dict(argv0="pi", pid=12, cwd="/work")),
                    "title": dict(title="same name"),
                }[args[6]]
            )
        if args[:2] == ("block", "inspect"):
            return '{"session_id":"one"}'
        if args[0] == "api":
            return '{"clients":[{"client_id":"client:a","info":{"kind":"app"}}]}'
        if args[:2] in [("-C", "client:a"), ("block", "focus")]:
            return ""
        self.fail(f"Unexpected command {args}")

    def test_cross_session_inventory_and_focus(self):
        with patch.object(bridge, "rex", self.command):
            agents = bridge.handle(dict(action="inventory"))["agents"]
            self.assertEqual(set(agents), {"onelocal", "twolocal"})
            self.assertEqual(agents["twolocal"]["state"], "working")
            bridge.handle(
                dict(
                    action="focus",
                    pi="onelocal",
                    target="twolocal",
                    session="two",
                    cwd="/work",
                    pid=12,
                )
            )
        self.assertEqual(
            self.calls[-2:],
            [
                ("-C", "client:a", "do", "session.select", "session_id=two"),
                ("block", "focus", "-s", "two", "twolocal"),
            ],
        )

    def test_stale_pid_session_cwd_or_missing_pane_never_acts(self):
        with patch.object(bridge, "rex", self.command):
            for action in ("focus", "diff"):
                req = dict(
                    action=action,
                    pi="onelocal",
                    target="twolocal",
                    session="two",
                    cwd="/work",
                    pid=12,
                )
                for change in [
                    dict(pid=99),
                    dict(session="one"),
                    dict(cwd="/other"),
                    dict(target="gone"),
                ]:
                    result = bridge.handle({**req, **change})
                    self.assertIn("Pane changed", result["message"])
        self.assertFalse(any(args[:2] == ("block", "focus") for args in self.calls))
