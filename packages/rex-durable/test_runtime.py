"""Process-level contracts; fake CLIs never contact a model or a Rex server."""

import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest


RUNTIME = Path(__file__).with_name("runtime.py")


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="rex durable ")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.env = {**os.environ, "HOME": str(self.root), "XDG_STATE_HOME": str(self.root / "state")}
        self.env.pop("REX_SERVER", None)
        self.env["PATH"] = f"{self.root}:{os.environ['PATH']}"
        for name in ("pi", "rex"):
            script = self.root / name
            script.write_text(
                f"#!{sys.executable}\n"
                "import json, os, pathlib, sys\n"
                "args = sys.argv[1:]\n"
                "if pathlib.Path(sys.argv[0]).name == 'pi':\n"
                "    path = pathlib.Path(args[args.index('--session') + 1])\n"
                "    if not path.exists(): path.write_text('original conversation\\n')\n"
                "print(json.dumps({'pid': os.getpid(), 'args': args}), flush=True)\n"
                "sys.stdin.readline()\n"
            )
            script.chmod(0o755)

    def start(self, action, *arguments):
        process = subprocess.Popen(
            [sys.executable, str(RUNTIME), action, *arguments],
            env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        self.addCleanup(self.stop, process)
        ready = process.stdout.readline()
        self.assertTrue(ready, process.stderr.read() if process.poll() is not None else "no ready message")
        return process, json.loads(ready)

    def stop(self, process):
        if process.poll() is None:
            process.terminate()
        process.communicate(timeout=5)

    def rejected(self, action, *arguments):
        result = subprocess.run(
            [sys.executable, str(RUNTIME), action, *arguments],
            env=self.env, input="", capture_output=True, text=True, timeout=5,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        return result.stderr

    def test_exact_resume_and_lifetime_duplicate_lock(self):
        original, ready = self.start("pi", "--model=provider/model", "--name", "two words")
        path = Path(ready["args"][1])
        before = path.read_bytes()
        self.assertEqual(path.parent, self.root / "state/rex-durable/pi")
        self.assertEqual(ready["args"][2], "--extension")
        self.assertEqual(ready["args"][4:], ["--model", "provider/model", "--name", "two words"])
        self.assertIn("already running", self.rejected("pi", "--session", str(path)))
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
        self.stop(original)
        resumed, again = self.start("pi", "--session", str(path))
        self.assertEqual(again["args"][:2], ["--session", str(path)])
        self.assertEqual(len(again["args"]), 4)
        self.assertEqual(path.read_bytes(), before)
        self.stop(resumed)

    def test_workers_foreign_transcripts_and_missing_files_are_refused(self):
        task = self.root / "arbitrary space/tasks/task"
        task.mkdir(parents=True)
        transcript = task / "session.jsonl"
        transcript.write_bytes(b"saved conversation")
        evidence = {name: b"saved " + name.encode() for name in ("output.txt", "result.json")}
        for name, data in evidence.items():
            (task / name).write_bytes(data)
        self.assertIn("only transcripts owned", self.rejected("pi", "--session", str(transcript)))
        self.rejected("pi", "--print", "repeat worker")
        self.rejected("pi", "--mode", "rpc")
        self.rejected("pi", "repeat worker")
        missing = self.root / "state/rex-durable/pi/missing.jsonl"
        self.assertIn("transcript missing", self.rejected("pi", "--session", str(missing)))
        self.assertFalse(missing.exists())
        self.assertEqual(transcript.read_bytes(), b"saved conversation")
        for name, data in evidence.items():
            self.assertEqual((task / name).read_bytes(), data)

    def test_killed_supervisor_does_not_release_live_child_lock(self):
        supervisor, ready = self.start("pi")
        path = ready["args"][1]
        # This is exactly the disposable fake Pi PID printed above, not a
        # process-name match. Kill only this fixture after killing its parent.
        self.addCleanup(os.kill, ready["pid"], signal.SIGTERM)
        supervisor.kill()
        supervisor.wait(timeout=5)
        self.assertIn("already running", self.rejected("pi", "--session", path))

    def test_operations_serialize_and_explicit_servers_need_separate_state(self):
        operation, ready = self.start("run", "mode=save")
        self.assertIn("mode=save", ready["args"])
        self.assertIn("--autostart=false", ready["args"])
        self.assertIn("already running", self.rejected("run", "mode=reopen"))
        self.assertIn("only local", self.rejected("run", "mode=save", "server=ssh://other"))
        self.assertIn("state_dir", self.rejected("run", "mode=save", "server=unix:///tmp/other.sock"))
        watcher, _ = self.start("run", "mode=watch")
        self.assertIn("already running", self.rejected("run", "mode=watch"))
        self.stop(watcher)
        self.stop(operation)
        preview, ready = self.start("run", "mode=repair", "dry_run=true", "from=before-close")
        self.assertIn("mode=repair", ready["args"])
        self.assertIn("dry_run=true", ready["args"])
        self.assertIn("from=before-close", ready["args"])
        self.assertIn("already running", self.rejected("run", "mode=repair"))
        self.stop(preview)


if __name__ == "__main__":
    unittest.main()
