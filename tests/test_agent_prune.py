import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "config/mole/prune-agent-data.sh"


class AgentPruneTest(unittest.TestCase):
    def test_worktree_removal_preserves_unpublished_commits_and_git_safety_checks(self):
        for state in ("unreferenced", "branch", "tag", "remote", "dirty", "locked", "recent"):
            with self.subTest(state=state), tempfile.TemporaryDirectory() as tmp:
                home = Path(tmp)
                repo = home / "src/project"
                repo.mkdir(parents=True)

                def git(*args, cwd=repo):
                    return subprocess.check_output(
                        ["git", "-C", str(cwd), *args], text=True, stderr=subprocess.PIPE
                    ).strip()

                git("init", "-b", "main")
                git("config", "user.name", "Prune Test")
                git("config", "user.email", "prune@example.invalid")
                git("config", "commit.gpgsign", "false")
                git("config", "core.hooksPath", "/dev/null")
                git("commit", "--allow-empty", "-m", "Base")
                worktree = repo / ".claude/worktrees/task"
                git("worktree", "add", "--detach", str(worktree))
                (worktree / "work.txt").write_text("unpublished work\n")
                git("add", "work.txt", cwd=worktree)
                git("commit", "-m", "Unique work", cwd=worktree)
                head = git("rev-parse", "HEAD", cwd=worktree)

                if state != "unreferenced":
                    # A descendant ref retains HEAD too; equality is insufficient.
                    descendant = git("commit-tree", "HEAD^{tree}", "-p", "HEAD", "-m", "Later", cwd=worktree)
                    ref = {"tag": "refs/tags/saved", "remote": "refs/remotes/origin/saved"}.get(
                        state, "refs/heads/saved"
                    )
                    git("update-ref", ref, descendant)
                if state == "dirty":
                    (worktree / "work.txt").write_text("uncommitted work\n")
                if state == "locked":
                    git("worktree", "lock", str(worktree))

                gitdir = Path(git("rev-parse", "--absolute-git-dir", cwd=worktree))
                old = time.time() - 60 * 24 * 60 * 60
                for name in ("HEAD", "index"):
                    os.utime(gitdir / name, (old, old))
                if state == "recent":
                    os.utime(gitdir / "HEAD", None)

                result = subprocess.run(
                    ["bash", str(SCRIPT)],
                    cwd=repo,
                    env={**os.environ, "HOME": str(home), "AGENT_PRUNE_AGE_DAYS": "30",
                         "AGENT_PRUNE_DRY_RUN": "0", "AGENT_PRUNE_TMP_ROOT": str(home / "scratch")},
                    capture_output=True, text=True,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(worktree.exists(), state not in ("branch", "tag", "remote"), result.stdout)
                unreachable = git("fsck", "--unreachable", "--no-reflogs")
                self.assertNotIn(f"unreachable commit {head}", unreachable)


if __name__ == "__main__":
    unittest.main()
