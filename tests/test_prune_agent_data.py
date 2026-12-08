"""Weekly agent-data prune keeps recent, dirty and non-git state."""

import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "config/mole/prune-agent-data.sh"
OLD = time.time() - 60 * 86400


def age(path: Path) -> None:
    for root, dirs, files in os.walk(path):
        for name in dirs + files:
            os.utime(Path(root) / name, (OLD, OLD))
    os.utime(path, (OLD, OLD))


def git(*args: str, cwd: Path) -> str:
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", *args],
        cwd=cwd, env=env, check=True, capture_output=True, text=True,
    ).stdout.strip()


class PruneAgentDataTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.tmp_root = self.home / "tmp-s"

    def run_prune(self, dry: bool = False) -> str:
        env = {
            **os.environ,
            "HOME": str(self.home),
            "AGENT_PRUNE_TMP_ROOT": str(self.tmp_root),
            "AGENT_PRUNE_DRY_RUN": "1" if dry else "0",
            "GIT_CONFIG_GLOBAL": os.devnull,
        }
        return subprocess.run(["bash", str(SCRIPT)], env=env, check=True, capture_output=True, text=True).stdout

    def test_removes_only_idle_directories(self):
        old_job = self.home / ".claude/jobs/old"
        new_job = self.home / ".claude/jobs/new"
        old_scratch = self.tmp_root / "111"
        for path in (old_job, new_job, old_scratch):
            path.mkdir(parents=True)
            (path / "out.txt").write_text("x")
        age(old_job)
        age(old_scratch)
        # A recent file deep inside keeps an otherwise old folder.
        mixed = self.home / ".codex/visualizations/mixed"
        (mixed / "deep").mkdir(parents=True)
        (mixed / "deep/old.txt").write_text("x")
        age(mixed)
        (mixed / "deep/new.txt").write_text("x")

        self.assertIn("would remove", self.run_prune(dry=True))
        self.assertTrue(old_job.exists())

        self.run_prune()
        self.assertFalse(old_job.exists())
        self.assertFalse(old_scratch.exists())
        self.assertTrue(new_job.exists())
        self.assertTrue(mixed.exists())

    def test_worktrees_removed_only_when_idle_and_clean(self):
        repo = self.home / "src/org/repo"
        repo.mkdir(parents=True)
        git("init", "-q", cwd=repo)
        (repo / "f").write_text("x")
        git("add", "f", cwd=repo)
        git("commit", "-qm", "init", cwd=repo)
        trees = repo / ".claude/worktrees"
        for name in ("clean", "dirty", "recent"):
            git("worktree", "add", "-q", "--detach", str(trees / name), cwd=repo)
        (trees / "dirty/f").write_text("changed")
        for name in ("clean", "dirty"):
            gitdir = Path(git("rev-parse", "--absolute-git-dir", cwd=trees / name))
            for meta in ("index", "HEAD"):
                os.utime(gitdir / meta, (OLD, OLD))

        out = self.run_prune()
        self.assertFalse((trees / "clean").exists())
        self.assertTrue((trees / "dirty/f").read_text() == "changed")
        self.assertTrue((trees / "recent").exists())
        self.assertIn("kept worktree", out)


if __name__ == "__main__":
    unittest.main()
