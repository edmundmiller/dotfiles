import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "config/rex/jj-workspace.py"

# Stub rex: logs every call, serves one in-memory session list from a file.
REX_STUB = r"""#!/usr/bin/env python3
import json, os, pathlib, sys
state = pathlib.Path(os.environ["STUB_DIR"])
with (state / "rex.log").open("a") as log:
    log.write(json.dumps(sys.argv[1:]) + "\n")
sessions = state / "sessions.json"
known = json.loads(sessions.read_text()) if sessions.exists() else []
if sys.argv[1:3] == ["whoami", "--json"]:
    print(json.dumps({"endpoint": "unix:/tmp/stub.sock"}))
elif sys.argv[1:3] == ["ls", "--json"]:
    print(json.dumps({"sessions": known}))
elif sys.argv[1:4] == ["api", "call", "session.create"]:
    request = json.loads(sys.argv[4])
    created = {"session_id": f"session-{len(known) + 1}", "label": request["label"]}
    sessions.write_text(json.dumps(known + [created]))
    (state / "create.json").write_text(sys.argv[4])
    print(json.dumps(created))
else:
    sys.exit(f"unexpected rex call: {sys.argv[1:]}")
"""

AGENT_RUN_STUB = r"""#!/usr/bin/env python3
import json, os, pathlib, sys
state = pathlib.Path(os.environ["STUB_DIR"])
with (state / "agent-run.log").open("a") as log:
    log.write(json.dumps(sys.argv[1:]) + "\n")
print(json.dumps({"receiptPath": str(state / "receipt.json")}))
"""


class RexJjTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.stubs = self.root / "stubs"
        self.stubs.mkdir()
        for name, body in (("rex", REX_STUB), ("agent-run", AGENT_RUN_STUB)):
            stub = self.stubs / name
            stub.write_text(body)
            stub.chmod(stub.stat().st_mode | stat.S_IXUSR)
        self.agent = self.stubs / "fake-agent"
        self.agent.write_text("#!/bin/sh\n")
        self.agent.chmod(0o755)
        self.env = {
            key: value for key, value in os.environ.items() if key != "AGENT"
        } | {
            "PATH": f"{self.stubs}{os.pathsep}{os.environ['PATH']}",
            "STUB_DIR": str(self.stubs),
            "XDG_DATA_HOME": str(self.root / "data"),
            "JJ_CONFIG": str(self.root / "jj-config.toml"),
        }
        (self.root / "jj-config.toml").write_text(
            '[user]\nname = "Test"\nemail = "test@example.com"\n'
            '[signing]\nbehavior = "drop"\n'
        )
        self.repo = self.root / "repo"
        subprocess.run(
            ["jj", "git", "init", str(self.repo)],
            env=self.env,
            check=True,
            capture_output=True,
        )

    def rex_jj(self, *args, **env):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            env=self.env | env,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )

    def log(self, name):
        path = self.stubs / f"{name}.log"
        return (
            [json.loads(line) for line in path.read_text().splitlines()]
            if path.exists()
            else []
        )

    def jj(self, *args, cwd):
        return subprocess.run(
            ["jj", *args],
            cwd=cwd,
            env=self.env,
            check=True,
            capture_output=True,
            text=True,
        ).stdout

    def test_no_session_creates_checkout_bookmark_and_receipt_without_rex(self):
        result = self.rex_jj(
            "new",
            "quiet-task",
            "--repo",
            str(self.repo),
            "--base",
            "root()",
            "--no-session",
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        printed = json.loads(result.stdout)
        workspace = Path(printed["workspace"])
        self.assertEqual(
            printed,
            {
                "workspace": str(workspace),
                "bookmark": "quiet-task",
                "receiptPath": str(self.stubs / "receipt.json"),
            },
        )
        self.assertEqual(workspace.name, "quiet-task")
        self.assertTrue(workspace.is_relative_to(self.root / "data/rex/workspaces"))
        self.assertEqual(
            self.jj("workspace", "list", "-T", 'name ++ "\n"', cwd=self.repo).split(),
            ["default", "quiet-task"],
        )
        self.assertEqual(
            self.jj(
                "log",
                "--no-graph",
                "-r",
                "quiet-task",
                "-T",
                "working_copies",
                cwd=workspace,
            ).strip(),
            "quiet-task@",
        )
        self.assertEqual(
            json.loads((workspace / ".jj/rex-session.json").read_text()),
            {"receiptPath": str(self.stubs / "receipt.json")},
        )
        # No Rex call of any kind: no session, no server probe.
        self.assertEqual(self.log("rex"), [])
        self.assertEqual(
            self.log("agent-run"),
            [
                [
                    "start",
                    "--repo",
                    str(workspace),
                    "--task",
                    "quiet-task",
                    "--runtime",
                    "unknown",
                ]
            ],
        )

    def test_no_session_records_agent_runtime_when_set(self):
        result = self.rex_jj(
            "new",
            "named",
            "--repo",
            str(self.repo),
            "--base",
            "root()",
            "--no-session",
            AGENT="pi",
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.log("agent-run")[0][-2:], ["--runtime", "pi"])

    def test_no_session_rejects_client_before_creating_anything(self):
        result = self.rex_jj(
            "new", "picky", "--repo", str(self.repo), "--no-session", "--client", "mac"
        )

        self.assertEqual(result.returncode, 1)
        self.assertIn("--client", result.stderr)
        self.assertEqual(
            self.jj("workspace", "list", "-T", 'name ++ "\n"', cwd=self.repo).split(),
            ["default"],
        )

    def test_open_creates_session_on_demand_for_quiet_workspace(self):
        created = self.rex_jj(
            "new", "later", "--repo", str(self.repo), "--base", "root()", "--no-session"
        )
        workspace = json.loads(created.stdout)["workspace"]

        opened = self.rex_jj("open", workspace, "--agent", str(self.agent))

        self.assertEqual(opened.returncode, 0, opened.stderr)
        state = json.loads(opened.stdout)
        self.assertEqual(state["session_id"], "session-1")
        self.assertFalse(state["reused"])
        self.assertEqual(state["receiptPath"], str(self.stubs / "receipt.json"))
        request = json.loads((self.stubs / "create.json").read_text())
        self.assertEqual(request["label"], "later")
        self.assertEqual(
            [window["window_label"] for window in request["initial_windows"]],
            ["review", "agent"],
        )
        # The quiet receipt is reused, not started twice.
        self.assertEqual(len(self.log("agent-run")), 1)

        again = self.rex_jj("open", workspace, "--agent", str(self.agent))
        self.assertTrue(json.loads(again.stdout)["reused"])

    def test_default_new_still_requires_agent_and_opens_session(self):
        missing = self.rex_jj(
            "new", "loud", "--repo", str(self.repo), "--base", "root()"
        )
        self.assertEqual(missing.returncode, 1)
        self.assertIn("Set AGENT", missing.stderr)

        result = self.rex_jj(
            "new",
            "loud",
            "--repo",
            str(self.repo),
            "--base",
            "root()",
            AGENT=str(self.agent),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        state = json.loads(result.stdout)
        self.assertEqual(state["session_id"], "session-1")
        self.assertEqual(self.log("agent-run")[0][-2:], ["--runtime", str(self.agent)])


if __name__ == "__main__":
    unittest.main()
