"""Exercise the orchestrate launcher against an isolated Rex server with a stand-in agent."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "config/rex/orchestrate.lua"
REX = shutil.which("rex")

# A process, not a model: it reports Program Status the way the Claude hooks do.
AGENT = """
import base64, json, pathlib, sys, time
args = sys.argv[1:]
with (pathlib.Path(__file__).parent / "calls.jsonl").open("a") as stream:
    stream.write(json.dumps(args) + "\\n")
def status(state, extra=""):
    sys.stdout.write("\\033]7501;state=" + state + ":app=fake" + extra + "\\033\\\\")
    sys.stdout.flush()
prompt = args[2] if len(args) > 2 else ""
status("idle")
if prompt:
    status("working")
    time.sleep(0.5)
if prompt == "finish":
    status("done")
if prompt == "ask":
    status("blocked", ":kind=permission:msg=" + base64.b64encode(b"Allow edit?").decode())
if prompt == "crash":
    sys.exit(7)
time.sleep(120)
"""


@unittest.skipUnless(REX, "requires Rex")
class RexOrchestrateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="rex-orchestrate-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.endpoint = f"unix://{self.root}/server.sock"
        # Apply the module's path substitution so the palette actions load the script.
        (self.root / "init.lua").write_text(
            (ROOT / "config/rex/init.lua")
            .read_text()
            .replace("@rexOrchestrate@", str(SCRIPT))
        )
        self.agent = self.root / "agent"
        self.agent.write_text(f"#!{sys.executable}\n{AGENT}")
        self.agent.chmod(0o755)
        self.log = (self.root / "server.log").open("w")
        self.addCleanup(self.log.close)
        self.server = subprocess.Popen(
            [
                REX,
                "server",
                "run",
                "--listen",
                self.endpoint,
                "--state-dir",
                str(self.root / "server-state"),
                "--config",
                str(self.root / "init.lua"),
            ],
            stdout=self.log,
            stderr=self.log,
        )
        self.addCleanup(self.stop_server)
        deadline = time.monotonic() + 10
        while self.rex("whoami", "--json", check=False).returncode != 0:
            if time.monotonic() > deadline:
                self.fail((self.root / "server.log").read_text())
            time.sleep(0.1)
        self.main = self.do(None, "main", name="calc")

    def stop_server(self):
        if self.server.poll() is None:
            self.rex("server", "stop", check=False)
            self.server.wait(timeout=10)

    def rex(self, *args, check=True):
        return subprocess.run(
            [REX, "--autostart=false", "-S", self.endpoint, *args],
            capture_output=True,
            text=True,
            timeout=20,
            check=check,
        )

    def run_do(self, target, command, **values):
        values |= {
            "command": command,
            "agent": str(self.agent),
            "state": str(self.root / "state"),
        }
        if command in ("main", "worker"):
            values.setdefault("cwd", str(self.root))
        scope = ["-s", target] if target else []
        return self.rex(
            "do", *scope, str(SCRIPT), "--args", json.dumps(values), check=False
        )

    def do(self, target, command, **values):
        result = self.run_do(target, command, **values)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def sessions(self):
        return [
            s["label"] for s in json.loads(self.rex("ls", "--json").stdout)["sessions"]
        ]

    def tabs(self, target):
        view = json.loads(self.rex("session", "inspect", target, "--json").stdout)
        return [w.get("label") for w in view["windows"]]

    def test_main_agent_tab_and_orchestrator_session_share_a_name(self):
        job = self.main["job"]
        self.assertEqual(sorted(self.sessions()), ["calc", "main"])
        self.assertEqual(self.tabs(self.main["session_id"]), ["calc"])
        self.assertEqual(self.tabs(job["session_id"]), ["Orchestrator"])

        # A second main agent is a second tab of the same main session.
        other = self.do(None, "main", name="docs")
        self.assertEqual(other["session_id"], self.main["session_id"])
        self.assertEqual(self.tabs(self.main["session_id"]), ["calc", "docs"])
        for taken in ("calc", "docs", "main"):
            again = self.run_do(None, "main", name=taken)
            self.assertNotEqual(again.returncode, 0, taken)
            self.assertIn("already exists", again.stdout + again.stderr)
        self.assertEqual(sorted(self.sessions()), ["calc", "docs", "main"])

        calls = [
            json.loads(line)
            for line in (self.root / "calls.jsonl").read_text().splitlines()
        ]
        # Both agents start with a role and no prompt, and each role names the other.
        orchestrator, main = sorted(
            calls[:2], key=lambda call: "main agent for" in call[1]
        )
        self.assertEqual([len(orchestrator), len(main)], [2, 2])
        self.assertIn('the tab "calc" of the session "main"', orchestrator[1])
        self.assertIn('session="$REX_SESSION"', orchestrator[1])
        target = f"-s {job['session_id']} -b {job['block_id']}"
        self.assertIn(f"rex send {target} ", main[1])
        self.assertIn(f"rex send-key {target} enter", main[1])
        self.assertIn(
            f"-s {job['session_id']} '{SCRIPT}' command=wait blocks={job['block_id']}",
            main[1],
        )
        self.assertIn(self.main["report"], main[1])

        # An orchestrator that has not been given a job is not reported as done.
        idle = self.run_do(
            job["session_id"], "wait", blocks=job["block_id"], timeout="2"
        )
        self.assertEqual(idle.returncode, 4, idle.stdout + idle.stderr)

    def test_wait_reports_only_when_workers_finish_or_need_attention(self):
        job = self.main["job"]
        reports = str(self.root / "state/calc")

        def worker(name, prompt):
            return self.do(
                None,
                "worker",
                session=job["session_id"],
                reports=reports,
                name=name,
                prompt=prompt,
            )["block"]

        done, held = worker("engine", "finish"), worker("app", "hold")
        quiet = self.run_do(
            job["session_id"], "wait", blocks=f"{done},{held}", timeout="3"
        )
        self.assertEqual(quiet.returncode, 4, quiet.stdout + quiet.stderr)
        self.assertIn(done + " done", quiet.stdout)
        self.assertIn(held + " working", quiet.stdout)
        self.assertIn("timeout", quiet.stdout)

        blocked = worker("styles", "ask")
        asked = self.run_do(
            job["session_id"], "wait", blocks=f"{done},{blocked}", timeout="10"
        )
        self.assertEqual(asked.returncode, 2, asked.stdout + asked.stderr)
        self.assertIn(blocked + " blocked: Allow edit?", asked.stdout)

        crashed = worker("html", "crash")
        lost = self.run_do(job["session_id"], "wait", blocks=crashed, timeout="10")
        self.assertEqual(lost.returncode, 2, lost.stdout + lost.stderr)
        self.assertIn(crashed + " exited 7", lost.stdout)

        self.rex("block", "close", "-s", job["session_id"], held)
        gone = self.run_do(job["session_id"], "wait", blocks=held, timeout="10")
        self.assertEqual(gone.returncode, 2, gone.stdout + gone.stderr)
        self.assertIn(held + " gone", gone.stdout)

    def test_palette_action_adds_a_main_agent_tab(self):
        result = self.rex(
            "do",
            "-s",
            self.main["session_id"],
            "orchestrate_main",
            "--args",
            json.dumps(
                {"agent": str(self.agent), "cwd": str(self.root), "name": "other"}
            ),
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        made = json.loads(result.stdout)
        self.assertEqual(made["session_id"], self.main["session_id"])
        self.assertEqual(self.tabs(self.main["session_id"]), ["calc", "other"])
        self.assertEqual(sorted(self.sessions()), ["calc", "main", "other"])


if __name__ == "__main__":
    unittest.main()
