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
        self.main = self.do(None, "main", name="main")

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
        if command in ("main", "new", "worker"):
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

    def test_orchestrator_tab_and_worker_session_share_a_name(self):
        job = self.do(self.main["session_id"], "new", name="calc", goal="finish")
        tabs = json.loads(
            self.rex("session", "inspect", self.main["session_id"], "--json").stdout
        )
        labels = {w["window_id"]: w.get("label") for w in tabs["windows"]}
        self.assertEqual(labels[job["window_id"]], "calc")
        self.assertEqual(sorted(self.sessions()), ["calc", "main"])
        # The main tab keeps focus when an orchestrator starts.
        self.assertNotEqual(tabs["active_window_id"], job["window_id"])

        again = self.run_do(self.main["session_id"], "new", name="calc", goal="finish")
        self.assertNotEqual(again.returncode, 0)
        self.assertIn("already exists", again.stdout + again.stderr)
        self.assertEqual(sorted(self.sessions()), ["calc", "main"])

        calls = [
            json.loads(line)
            for line in (self.root / "calls.jsonl").read_text().splitlines()
        ]
        self.assertEqual(len(calls[0]), 2)  # main has a role and no prompt
        self.assertIn(str(SCRIPT), calls[0][1])
        self.assertIn(job["session_id"], calls[1][1])
        self.assertEqual(calls[1][2], "finish")

        # The printed wait command is what the main agent runs.
        self.assertIn(self.main["session_id"], job["wait"])
        waited = self.run_do(self.main["session_id"], "wait", blocks=job["block_id"])
        self.assertEqual(waited.returncode, 0, waited.stdout + waited.stderr)
        self.assertIn(job["block_id"] + " done", waited.stdout)

    def test_wait_reports_only_when_workers_finish_or_need_attention(self):
        job = self.do(self.main["session_id"], "new", name="calc", goal="hold")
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

    def test_palette_actions_start_a_main_agent_and_a_job(self):
        values = {
            "agent": str(self.agent),
            "state": str(self.root / "state"),
            "cwd": str(self.root),
        }

        def action(action_name, **more):
            result = self.rex(
                "do",
                "-s",
                self.main["session_id"],
                action_name,
                "--args",
                json.dumps(values | more),
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return json.loads(result.stdout)

        job = action("orchestrate_job", name="calc", goal="finish")
        tabs = json.loads(
            self.rex("session", "inspect", self.main["session_id"], "--json").stdout
        )
        self.assertIn(job["window_id"], [w["window_id"] for w in tabs["windows"]])
        self.assertIn(self.main["session_id"], job["wait"])
        second = action("orchestrate_main", name="other")
        self.assertNotEqual(second["session_id"], self.main["session_id"])
        self.assertEqual(sorted(self.sessions()), ["calc", "main", "other"])


if __name__ == "__main__":
    unittest.main()
