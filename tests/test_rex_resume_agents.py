import importlib.util
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "config/rex/resume-agents.py"

_spec = importlib.util.spec_from_file_location("rex_resume_agents", SCRIPT)
resume = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(resume)

# Stub rex: serves sessions, blocks and foreground processes from panes.json and
# logs every call, so tests can assert exactly what was typed into which pane.
REX_STUB = r"""#!/usr/bin/env python3
import json, os, pathlib, sys
state = pathlib.Path(os.environ["STUB_DIR"])
args = sys.argv[1:]
with (state / "rex.log").open("a") as log:
    log.write(json.dumps(args) + "\n")
sessions = json.loads((state / "panes.json").read_text())
def opt(flag):
    return args[args.index(flag) + 1]
def bare(value):
    return value.split(":", 1)[-1]
if args[:2] == ["ls", "--json"]:
    print(json.dumps({"sessions": [{"session_id": s["session_id"], "label": s["label"]} for s in sessions]}))
elif args[:2] == ["block", "ls"]:
    session = next(s for s in sessions if bare(s["session_id"]) == bare(opt("-s")))
    print(json.dumps({"blocks": [{k: v for k, v in b.items() if k != "fg"} for b in session["blocks"]]}))
elif args[:2] == ["block", "call"] and args[-1] == "process":
    for s in sessions:
        for b in s["blocks"]:
            if bare(b["block_id"]) == bare(opt("-b")) and bare(s["session_id"]) == bare(opt("-s")):
                print(json.dumps({"foreground": b["fg"]}))
                sys.exit(0)
    sys.exit("block target not found")
elif args[0] in ("send", "send-key"):
    pass
else:
    sys.exit(f"unexpected rex call: {args}")
"""

T0 = datetime(2026, 12, 16, 9, 0, tzinfo=timezone.utc)


def uuid7(moment, tail):
    """A UUIDv7 for `moment`; `tail` (int) keeps fixtures distinct."""
    ms = int(moment.timestamp() * 1000)
    digits = f"{ms:012x}7{tail:03x}8{tail:015x}"
    return f"{digits[:8]}-{digits[8:12]}-{digits[12:16]}-{digits[16:20]}-{digits[20:]}"


def stamp(moment):
    return moment.isoformat().replace("+00:00", "Z")


class Uuid7AndParsingTests(unittest.TestCase):
    def test_uuid7_time_round_trips_and_rejects_other_versions(self):
        moment = datetime(2026, 12, 17, 14, 12, 29, 799000, tzinfo=timezone.utc)
        self.assertEqual(resume.uuid7_time(uuid7(moment, 1)), moment)
        self.assertEqual(resume.uuid7_time("block:" + uuid7(moment, 2)), moment)
        # Real IDs from the 2026-12-17 restart: Pi session and its Rex block.
        self.assertEqual(
            resume.uuid7_time("01a28458-ebe7-72b6-bce3-7dfd66ae5fa3"),
            datetime(2026, 12, 17, 14, 12, 29, 799000, tzinfo=timezone.utc),
        )
        self.assertIsNone(resume.uuid7_time("ba933560-ea02-4921-96a2-6cc6d429af46"))
        self.assertIsNone(resume.uuid7_time("not-a-uuid"))

    def test_agent_commands_parse_per_runtime(self):
        self.assertEqual(resume.parse_agent_command(["pi", "--session", "P"]), ("pi", "P"))
        self.assertEqual(resume.parse_agent_command(["/nix/store/x/bin/claude", "--resume", "C"]), ("claude", "C"))
        self.assertEqual(resume.parse_agent_command(["claude", "-r", "C"]), ("claude", "C"))
        self.assertEqual(resume.parse_agent_command(["codex", "resume", "X"]), ("codex", "X"))
        self.assertIsNone(resume.parse_agent_command(["pi"]))
        self.assertIsNone(resume.parse_agent_command(["vim", "--session", "S"]))
        self.assertIsNone(resume.parse_agent_command([]))

    def test_transcript_directory_encodings(self):
        cwd = "/Users/e/.config/dotfiles"
        self.assertEqual(resume.pi_session_dir(Path("/p"), cwd).name, "--Users-e-.config-dotfiles--")
        self.assertEqual(resume.claude_project_dir(Path("/c"), cwd).name, "-Users-e--config-dotfiles")


class SurveyAndResumeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.stubs = self.root / "stubs"
        self.stubs.mkdir()
        stub = self.stubs / "rex"
        stub.write_text(REX_STUB)
        stub.chmod(stub.stat().st_mode | stat.S_IXUSR)
        self.state = self.root / "rex-state"
        self.pi = self.root / "pi-sessions"
        self.claude = self.root / "claude-projects"
        self.cwd = str(self.root / "work")
        self.other_cwd = str(self.root / "elsewhere")

        # Block A: bare shell; an older snapshot generation still names a Pi
        # session, the newer post-restart generation does not.
        self.block_a = uuid7(T0, 0xA)
        self.pi_a = uuid7(T0 + timedelta(seconds=20), 0xA1)
        self.snapshot(self.block_a, 41, {"process_cwd": self.cwd, "resume": {
            "command": ["pi", "--session", self.pi_a], "dir": self.cwd, "rule": "pi",
            "env": ["PI_CODING_AGENT_DIR=/agent dir"], "time": int(T0.timestamp()) + 30}})
        self.snapshot(self.block_a, 57, {"process_cwd": self.cwd})
        self.pi_session(self.pi_a, self.cwd, [
            ("user", "Fix the flaky test", None),
            ("assistant", "Running it now", "toolUse"),
            ("toolResult", "ok", None),
        ])

        # Block B: no snapshot command; one Claude session in the window and cwd,
        # plus decoys outside the window and in another directory.
        b_time = T0 + timedelta(hours=1)
        self.block_b = uuid7(b_time, 0xB)
        self.snapshot(self.block_b, 3, {"process_cwd": self.cwd})
        self.claude_b = "c0ffee00-0000-4000-8000-00000000000b"
        self.claude_session(self.claude_b, self.cwd, b_time + timedelta(seconds=60), [
            ("user", "<command-name>/clear</command-name>", None),
            ("user", "Write the release notes", None),
            ("assistant", "Done: release notes are in NOTES.md.", "end_turn"),
        ])
        self.claude_session("c0ffee00-0000-4000-8000-0000000000b2", self.cwd, b_time + timedelta(minutes=10),
                            [("user", "late session", None)])
        self.claude_session("c0ffee00-0000-4000-8000-0000000000b3", self.other_cwd, b_time + timedelta(seconds=30),
                            [("user", "other dir", None)])

        # Block C: two Pi sessions in the window -> ambiguous.
        c_time = T0 + timedelta(hours=2)
        self.block_c = uuid7(c_time, 0xC)
        self.snapshot(self.block_c, 1, {"process_cwd": self.cwd})
        self.pi_c1 = uuid7(c_time + timedelta(seconds=10), 0xC1)
        self.pi_c2 = uuid7(c_time + timedelta(seconds=90), 0xC2)
        self.pi_session(self.pi_c1, self.cwd, [("user", "first", None), ("assistant", "Should I ship it?", "stop")])
        self.pi_session(self.pi_c2, self.cwd, [("user", "second", None), ("assistant", "READY abc /tmp/x", "stop")])

        # Block D: an agent is running in the foreground; never a resume target.
        self.block_d = uuid7(T0 + timedelta(hours=3), 0xD)
        self.pi_d = uuid7(T0 + timedelta(hours=3, seconds=5), 0xD1)
        self.snapshot(self.block_d, 2, {"process_cwd": self.cwd, "resume": {
            "command": ["pi", "--session", self.pi_d], "dir": self.cwd}})
        self.pi_session(self.pi_d, self.cwd, [("user", "live", None)])

        shell = {"name": "zsh", "argv0": "-zsh", "cwd": str(Path.home())}
        (self.stubs / "panes.json").write_text(json.dumps([
            {"session_id": "session:" + uuid7(T0, 0x51), "label": "alpha", "blocks": [
                {"block_id": "block:" + self.block_a, "flavor": "com.superlogical.terminal.shell", "fg": shell},
                {"block_id": "block:" + self.block_b, "flavor": "com.superlogical.terminal.shell", "fg": shell},
                {"block_id": "block:" + uuid7(T0, 0xE), "flavor": "com.superlogical.markdown", "fg": shell},
            ]},
            {"session_id": "session:" + uuid7(T0, 0x52), "label": "beta", "blocks": [
                {"block_id": "block:" + self.block_c, "flavor": "com.superlogical.terminal.shell", "fg": shell},
                {"block_id": "block:" + self.block_d, "flavor": "com.superlogical.terminal.shell",
                 "fg": {"name": "pi", "cwd": self.cwd}},
            ]},
        ]))

    # fixture builders -------------------------------------------------------

    def snapshot(self, block, generation, state):
        path = self.state / "servers/abc123/snapshot/blocks" / block / str(generation) / "state.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"version": 1, **state}))

    def pi_session(self, session_id, cwd, turns):
        start = resume.uuid7_time(session_id)
        directory = resume.pi_session_dir(self.pi, cwd)
        directory.mkdir(parents=True, exist_ok=True)
        lines = [{"type": "session", "version": 3, "id": session_id, "timestamp": stamp(start), "cwd": cwd}]
        for index, (role, text, stop) in enumerate(turns, start=1):
            message = {"role": role, "content": [{"type": "text", "text": text}]}
            if stop:
                message["stopReason"] = stop
            lines.append({"type": "message", "timestamp": stamp(start + timedelta(seconds=index)), "message": message})
        name = stamp(start).replace(":", "-").replace(".", "-") + "_" + session_id + ".jsonl"
        (directory / name).write_text("".join(json.dumps(line) + "\n" for line in lines))

    def claude_session(self, session_id, cwd, start, turns):
        directory = resume.claude_project_dir(self.claude, cwd)
        directory.mkdir(parents=True, exist_ok=True)
        lines = [{"type": "permission-mode", "permissionMode": "auto", "sessionId": session_id}]
        for index, (role, text, stop) in enumerate(turns):
            message = {"role": role, "content": text if role == "user" else [{"type": "text", "text": text}]}
            if stop:
                message["stop_reason"] = stop
            lines.append({"type": role, "sessionId": session_id, "cwd": cwd,
                          "timestamp": stamp(start + timedelta(seconds=index)), "message": message})
        (directory / f"{session_id}.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines))

    # helpers ----------------------------------------------------------------

    def run_tool(self, *args):
        env = os.environ | {"PATH": f"{self.stubs}{os.pathsep}{os.environ['PATH']}", "STUB_DIR": str(self.stubs)}
        env.pop("REX", None)
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--rex-state", str(self.state), "--pi-sessions", str(self.pi),
             "--claude-projects", str(self.claude), *args],
            env=env, capture_output=True, text=True, timeout=60, check=False,
        )

    def rex_calls(self, *verbs):
        path = self.stubs / "rex.log"
        calls = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
        return [call for call in calls if call[0] in verbs]

    def panes(self):
        result = self.run_tool("--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        return {resume.bare_uuid(p["block"]): p for p in json.loads(result.stdout)["panes"]}

    # tests ------------------------------------------------------------------

    def test_survey_matches_snapshot_window_and_reports_ambiguity_read_only(self):
        panes = self.panes()

        self.assertEqual(set(panes), {self.block_a, self.block_b, self.block_c, self.block_d})
        a = panes[self.block_a]["match"]
        self.assertEqual((a["source"], a["kind"], a["session_id"]), ("snapshot", "pi", self.pi_a))
        self.assertEqual(a["first_prompt"], "Fix the flaky test")
        self.assertEqual(a["last_assistant"], "Running it now")
        self.assertTrue(a["unfinished"])
        self.assertEqual(panes[self.block_a]["cwd"], self.cwd)

        b = panes[self.block_b]["match"]
        self.assertEqual((b["source"], b["kind"], b["session_id"]), ("uuidv7", "claude", self.claude_b))
        self.assertEqual(b["first_prompt"], "Write the release notes")
        self.assertFalse(b["unfinished"])
        self.assertEqual(b["last_activity"], stamp(T0 + timedelta(hours=1, seconds=62)))

        c = panes[self.block_c]["match"]
        self.assertEqual(c["source"], "ambiguous")
        self.assertEqual([x["session_id"] for x in c["candidates"]], [self.pi_c1, self.pi_c2])
        self.assertEqual([x["unfinished"] for x in c["candidates"]], [True, False])

        self.assertEqual(panes[self.block_d]["state"], "agent")
        self.assertIsNone(panes[self.block_d]["match"])
        self.assertEqual(self.rex_calls("send", "send-key"), [])

    def test_table_lists_every_terminal_pane(self):
        result = self.run_tool("--table")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("SESSION", result.stdout.splitlines()[0])
        for block in (self.block_a, self.block_b, self.block_c, self.block_d):
            self.assertIn(block[-6:], result.stdout)
        self.assertIn("2 candidates", result.stdout)
        self.assertIn("first: Write the release notes", result.stdout)

    def test_resume_sends_runtime_command_only_to_picked_panes(self):
        result = self.run_tool("--json", "--resume", self.block_a, self.block_b[-6:])
        self.assertEqual(result.returncode, 0, result.stderr)

        sends = self.rex_calls("send")
        self.assertEqual([call[call.index("-b") + 1] for call in sends], [self.block_a, self.block_b])
        self.assertEqual(sends[0][-1], f"cd {self.cwd} && 'PI_CODING_AGENT_DIR=/agent dir' pi --session {self.pi_a}")
        self.assertEqual(sends[1][-1], f"cd {self.cwd} && claude --resume {self.claude_b}")
        self.assertEqual([call[-1] for call in self.rex_calls("send-key")], ["enter", "enter"])
        self.assertEqual([r["status"] for r in json.loads(result.stdout)["resumed"]], ["sent", "sent"])

    def test_ambiguous_pane_needs_an_explicit_session(self):
        refused = self.run_tool("--resume", self.block_c)
        self.assertEqual(refused.returncode, 1)
        self.assertIn("ambiguous", refused.stderr)
        self.assertEqual(self.rex_calls("send"), [])

        picked = self.run_tool("--json", "--resume", f"{self.block_c}={self.pi_c2}")
        self.assertEqual(picked.returncode, 0, picked.stderr)
        self.assertEqual(self.rex_calls("send")[0][-1], f"cd {self.cwd} && pi --session {self.pi_c2}")

    def test_refuses_busy_pane_and_dry_run_sends_nothing(self):
        busy = self.run_tool("--resume", self.block_d)
        self.assertEqual(busy.returncode, 1)
        self.assertIn("not a bare shell", busy.stderr)

        dry = self.run_tool("--json", "--dry-run", "--resume", self.block_a)
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertEqual(json.loads(dry.stdout)["resumed"][0]["status"], "dry-run")
        self.assertEqual(self.rex_calls("send", "send-key"), [])


if __name__ == "__main__":
    unittest.main()
