"""Run with the archive job's Python 3.14 interpreter."""

import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


@unittest.skipUnless(sys.version_info >= (3, 14), "Archive job requires Python 3.14")
class TraceArchiveTests(unittest.TestCase):
    def test_empty_claude_placeholder_is_archived_only_after_first_write(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            trace = home / ".claude/projects/project/session.jsonl"
            trace.parent.mkdir(parents=True)
            trace.touch()
            archive = home / ".local/share/agent-traces/archive/claude-code/project/session.jsonl"
            command = [sys.executable, "-I", Path(__file__).with_name("archive.py")]
            output = subprocess.check_output(command, env={"HOME": directory}, text=True)
            self.assertIn("claude-code: 0 found, 0 added", output)
            self.assertFalse(archive.exists())
            trace.write_bytes(b'{"type":"user"}\n')
            output = subprocess.check_output(command, env={"HOME": directory}, text=True)
            self.assertIn("claude-code: 1 found, 1 added", output)
            self.assertEqual(len(list(archive.glob("*.zst"))), 1)

    def test_restore_versions_and_precompressed_sessions(self):
        from compression import zstd

        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            archive = home / ".local/share/agent-traces/archive"
            pi = home / ".pi/agent/sessions/project/session.jsonl"
            codex = home / ".codex/archived_sessions/rollout.jsonl.zst"
            pi.parent.mkdir(parents=True)
            codex.parent.mkdir(parents=True)
            first = b'{"text":"first"}\n'
            second = first + b'{"text":"second"}\n'
            pi.write_bytes(first)
            codex.write_bytes(zstd.compress(second))
            (pi.parent / "linked.jsonl").symlink_to(pi)

            def run():
                return subprocess.run(
                    [sys.executable, "-I", Path(__file__).with_name("archive.py")],
                    env={"HOME": directory}, capture_output=True, text=True,
                )

            run().check_returncode()
            pi.write_bytes(second)
            run().check_returncode()
            run().check_returncode()
            self.assertEqual(sum(p.is_file() for p in archive.rglob("*.zst")), 3)
            snapshots = archive / "pi/project/session.jsonl"
            for expected in (first, second):
                path = snapshots / (hashlib.sha256(expected).hexdigest() + ".zst")
                self.assertEqual(zstd.decompress(path.read_bytes()), expected)
            saved = next((archive / "codex-archived" / codex.name).glob("*.zst"))
            self.assertEqual(saved.read_bytes(), codex.read_bytes())
            self.assertEqual(saved.stat().st_mode & 0o077, 0)
            saved.write_bytes(b"truncated")
            self.assertNotEqual(run().returncode, 0)
            self.assertEqual(zstd.decompress(codex.read_bytes()), second)


if __name__ == "__main__":
    unittest.main()
