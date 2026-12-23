import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "packages/hey/oracle/agent-run"
TASKS = ROOT / "bin/hey.d"
FLAKE = ROOT / "flake.nix"
ORB_SETUP = ROOT / ".agents" / "setup"


class AgentRunTests(unittest.TestCase):
    def setUp(self) -> None:
        signing = patch.dict(
            os.environ,
            {
                "GIT_CONFIG_COUNT": "1",
                "GIT_CONFIG_KEY_0": "commit.gpgsign",
                "GIT_CONFIG_VALUE_0": "false",
            },
        )
        signing.start()
        self.addCleanup(signing.stop)

    def git_only_env(self, root: Path) -> dict[str, str]:
        bin_dir = root / "bin"
        bin_dir.mkdir()
        git_path = shutil.which("git")
        self.assertIsNotNone(git_path)
        (bin_dir / "git").symlink_to(git_path)
        return os.environ | {"PATH": str(bin_dir)}

    def run_cli(
        self,
        *args: str,
        cwd: Path | None = None,
        env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            cwd=cwd or ROOT,
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )

    def test_hey_and_git_hooks_use_the_nix_owned_prek_config(self) -> None:
        flake = FLAKE.read_text()
        hey = (TASKS / "check").read_text()

        self.assertIn(
            "packages.pre-commit-config = config.pre-commit.settings.configFile;",
            flake,
        )
        self.assertIn("install.enable = false;", flake)
        self.assertIn(
            "--config ${config.pre-commit.settings.configFile}",
            flake,
        )
        self.assertIn("scripts/validation.py", hey)
        validator = (ROOT / "scripts/validation.py").read_text()
        self.assertIn(".#pre-commit-config", validator)
        self.assertNotIn(".pre-commit-config.yaml", validator)
        self.assertIn("actionlint = {", flake)
        self.assertIn("agent-run-tests =", flake)

    def test_orb_setup_limits_nix_parallelism(self) -> None:
        setup = ORB_SETUP.read_text()

        self.assertIn('"eval-cores = 1"', setup)
        self.assertIn('"max-jobs = 1"', setup)
        self.assertIn('"cores = 1"', setup)
        self.assertIn('swapfile="/swapfile"', setup)
        self.assertIn('sudo fallocate -l 4G "$swapfile"', setup)
        self.assertIn('sudo /usr/sbin/swapon "$swapfile"', setup)

    def test_start_writes_a_git_receipt_without_jj_installed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            state = root / "state"
            subprocess.run(["git", "init", "-b", "main", str(repo)], check=True)

            result = self.run_cli(
                "start",
                "--repo",
                str(repo),
                "--task",
                "demo-task",
                "--runtime",
                "codex",
                "--model",
                "gpt-5",
                "--state-dir",
                str(state),
                env=self.git_only_env(root),
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            receipt = json.loads(result.stdout)
            self.assertEqual(receipt["schemaVersion"], 2)
            self.assertEqual(receipt["backend"], "git")
            self.assertEqual(receipt["task"], "demo-task")
            self.assertEqual(receipt["status"], "active")
            self.assertEqual(receipt["closeout"]["status"], "active")
            self.assertFalse(receipt["provenance"]["lateAdopted"])
            self.assertEqual(
                receipt["provenance"]["startRevision"], receipt["vcs"]["commitId"]
            )
            self.assertEqual(receipt["metrics"], {"retries": 0, "userCorrections": 0})
            self.assertTrue(Path(receipt["receiptPath"]).is_file())

            # An installed jj must still fall back when this is a Git-only repo.
            nested = repo / "nested"
            nested.mkdir()
            fallback = self.run_cli(
                "start",
                "--repo",
                str(nested),
                "--task",
                "demo-task",
                "--state-dir",
                str(state),
            )
            self.assertEqual(fallback.returncode, 0, fallback.stderr)
            git_receipt = json.loads(fallback.stdout)
            self.assertEqual(git_receipt["backend"], "git")
            self.assertEqual(git_receipt["repositoryRoot"], str(repo.resolve()))
            self.assertEqual(git_receipt["workspaceRoot"], str(nested.resolve()))
            self.assertEqual(
                git_receipt["vcs"],
                {"commitId": None, "branch": "main", "isWorktree": False},
            )
            self.assertEqual(
                git_receipt["provenance"],
                {
                    "lateAdopted": False,
                    "startRevision": None,
                    "destinationAtStart": None,
                    "remoteAtStart": None,
                },
            )
            self.assertFalse((repo / ".jj").exists())

    @unittest.skipUnless(shutil.which("jj"), "jj is not installed")
    def test_start_creates_an_isolated_jj_workspace_and_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            # Nix Python may return /tmp on macOS while jj canonicalizes it to /private/tmp.
            root = Path(tmp).resolve()
            repo = root / "repo"
            workspace = root / "workspaces" / "demo"
            state = root / "state"
            config = root / "jj.toml"
            config.write_text(
                '[user]\nname = "Test"\nemail = "test@example.invalid"\n'
                '[signing]\nbehavior = "drop"\n'
                '[revset-aliases]\n"trunk()" = "main"\n'
            )
            env = os.environ | {"JJ_CONFIG": str(config)}
            subprocess.run(["git", "init", "-b", "main", str(repo)], check=True)
            subprocess.run(
                ["jj", "git", "init", "--colocate", str(repo)],
                env=env,
                check=True,
                capture_output=True,
                text=True,
            )
            (repo / "base.txt").write_text("base\n")
            for command in (
                ["jj", "commit", "-m", "base"],
                ["jj", "bookmark", "create", "main", "-r", "@-"],
                [
                    "jj",
                    "git",
                    "remote",
                    "add",
                    "upstream",
                    "https://example.invalid/repo.git",
                ],
            ):
                subprocess.run(
                    command, cwd=repo, env=env, check=True, capture_output=True
                )

            result = self.run_cli(
                "start",
                "--repo",
                str(repo),
                "--workspace",
                str(workspace),
                "--task",
                "jj-demo",
                "--runtime",
                "pi",
                "--state-dir",
                str(state),
                env=env,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            receipt = json.loads(result.stdout)
            self.assertEqual(receipt["backend"], "jj")
            self.assertEqual(Path(receipt["workspaceRoot"]), workspace.resolve())
            self.assertTrue((workspace / ".jj").exists())
            self.assertTrue(receipt["vcs"]["changeId"])
            self.assertTrue(receipt["vcs"]["operationId"])

            non_colocated = root / "non-colocated"
            help_text = subprocess.check_output(
                ["jj", "workspace", "add", "--help"], cwd=repo, env=env, text=True
            )
            flags = ["--no-colocate"] if "--no-colocate" in help_text else []
            subprocess.run(
                [
                    "jj",
                    "workspace",
                    "add",
                    *flags,
                    "--name",
                    "plain",
                    str(non_colocated),
                ],
                cwd=repo,
                env=env,
                check=True,
                capture_output=True,
            )

            # Primary and linked workspaces have different roots and revisions.
            for checkout in (repo, workspace, non_colocated):
                nested = checkout / "nested"
                nested.mkdir()
                change, commit = subprocess.check_output(
                    [
                        "jj",
                        "log",
                        "--ignore-working-copy",
                        "-r",
                        "@",
                        "--no-graph",
                        "-T",
                        'change_id ++ "\\n" ++ commit_id',
                    ],
                    cwd=checkout,
                    env=env,
                    text=True,
                ).splitlines()
                operation = subprocess.check_output(
                    ["jj", "op", "log", "--limit", "1", "--no-graph", "-T", "id"],
                    cwd=checkout,
                    env=env,
                    text=True,
                ).strip()
                for command in ("start", "adopt"):
                    with self.subTest(checkout=checkout, command=command):
                        result = self.run_cli(
                            command,
                            "--repo",
                            str(nested),
                            "--task",
                            "nested-task",
                            "--state-dir",
                            str(state),
                            *(
                                ["--start-revision", commit, "--task-revision", commit]
                                if command == "adopt"
                                else []
                            ),
                            env=env,
                        )
                        self.assertEqual(result.returncode, 0, result.stderr)
                        recorded = json.loads(result.stdout)
                        self.assertEqual(recorded["repositoryRoot"], str(checkout))
                        self.assertEqual(recorded["workspaceRoot"], str(checkout))
                        self.assertEqual(
                            recorded["vcs"],
                            {
                                "changeId": change,
                                "commitId": commit,
                                "operationId": operation,
                            },
                        )
                        self.assertEqual(
                            recorded["provenance"],
                            {
                                "lateAdopted": command == "adopt",
                                "startRevision": commit,
                                "startChangeId": change,
                                "startOperationId": operation,
                                "destinationAtStart": "main",
                                "remoteAtStart": "upstream",
                            },
                        )

    def test_start_refuses_to_invent_jj_inside_a_git_worktree_without_jj(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            worktree = root / "worktree"
            subprocess.run(["git", "init", "-b", "main", str(repo)], check=True)
            subprocess.run(
                [
                    "git",
                    "-C",
                    str(repo),
                    "config",
                    "user.email",
                    "test@example.invalid",
                ],
                check=True,
            )
            subprocess.run(
                ["git", "-C", str(repo), "config", "user.name", "Test"], check=True
            )
            (repo / "base.txt").write_text("base\n")
            subprocess.run(["git", "-C", str(repo), "add", "base.txt"], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-m", "base"], check=True)
            subprocess.run(
                ["git", "-C", str(repo), "worktree", "add", str(worktree)], check=True
            )

            revision = subprocess.check_output(
                ["git", "-C", str(worktree), "rev-parse", "HEAD"], text=True
            ).strip()
            git_env = self.git_only_env(root)
            for env in (git_env, None):
                with self.subTest(jj_available=env is None):
                    recorded = self.run_cli(
                        "start",
                        "--repo",
                        str(worktree),
                        "--task",
                        "git-worktree",
                        "--state-dir",
                        str(root / "state"),
                        env=env,
                    )
                    self.assertEqual(recorded.returncode, 0, recorded.stderr)
                    receipt = json.loads(recorded.stdout)
                    self.assertEqual(receipt["backend"], "git")
                    self.assertEqual(receipt["repositoryRoot"], str(worktree.resolve()))
                    self.assertEqual(receipt["workspaceRoot"], str(worktree.resolve()))
                    self.assertEqual(
                        receipt["vcs"],
                        {
                            "commitId": revision,
                            "branch": "worktree",
                            "isWorktree": True,
                        },
                    )
                    self.assertEqual(
                        receipt["provenance"],
                        {
                            "lateAdopted": False,
                            "startRevision": revision,
                            "destinationAtStart": "main",
                            "remoteAtStart": None,
                        },
                    )
                    self.assertFalse((worktree / ".jj").exists())

            result = self.run_cli(
                "start",
                "--repo",
                str(worktree),
                "--workspace",
                str(root / "jj-workspace"),
                "--task",
                "boundary",
                "--state-dir",
                str(root / "state"),
                env=git_env,
            )

            self.assertEqual(result.returncode, 2)
            self.assertIn("Git worktree", result.stderr)
            self.assertIn("initialize jj from the primary checkout", result.stderr)

    def test_complete_and_sweep_report_false_done_signals(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            receipt = root / "run.json"
            receipt.write_text(
                json.dumps(
                    {
                        "schemaVersion": 1,
                        "runId": "run-1",
                        "task": "demo",
                        "backend": "jj",
                        "status": "active",
                        "startedAt": "2026-07-19T10:00:00Z",
                        "metrics": {"retries": 0, "userCorrections": 0},
                    }
                )
            )

            completed = self.run_cli(
                "complete",
                str(receipt),
                "--local-tip",
                "abc",
                "--remote-tip",
                "def",
                "--retries",
                "2",
                "--user-corrections",
                "1",
            )
            self.assertEqual(completed.returncode, 1)
            updated = json.loads(receipt.read_text())
            self.assertEqual(updated["status"], "false_done")
            self.assertFalse(updated["landing"]["remoteAligned"])

            swept = self.run_cli(
                "sweep", "--state-dir", str(root), "--since-days", "36500", "--json"
            )
            self.assertEqual(swept.returncode, 1)
            summary = json.loads(swept.stdout)
            self.assertEqual(summary["runs"], 1)
            self.assertEqual(summary["falseDone"], 1)
            self.assertEqual(summary["retries"], 2)
            self.assertEqual(summary["userCorrections"], 1)

    def test_checkpoint_keeps_partial_v2_receipt_open(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            receipt = root / "run.json"
            evidence = root / "evidence.txt"
            receipt.write_text(
                json.dumps(
                    {
                        "schemaVersion": 2,
                        "runId": "run-2",
                        "task": "demo",
                        "backend": "git",
                        "status": "active",
                        "startedAt": "2026-08-15T10:00:00Z",
                        "metrics": {"retries": 0, "userCorrections": 0},
                        "closeout": {"status": "active"},
                    }
                )
            )
            evidence.write_text(json.dumps({"localTip": "abc", "remoteTip": "abc"}))

            result = self.run_cli(
                "checkpoint",
                str(receipt),
                "--outcome",
                "landed_cleanup_deferred",
                "--task-revision",
                "task-1",
                "--evidence-json",
                str(evidence),
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            updated = json.loads(receipt.read_text())
            self.assertEqual(updated["status"], "active")
            self.assertEqual(updated["closeout"]["status"], "landed_cleanup_deferred")
            self.assertEqual(updated["closeout"]["taskRevisions"], ["task-1"])
            self.assertNotIn("completedAt", updated)

            swept = self.run_cli(
                "sweep", "--state-dir", str(root), "--since-days", "36500", "--json"
            )
            self.assertEqual(swept.returncode, 0, swept.stderr)
            summary = json.loads(swept.stdout)
            self.assertEqual(summary["active"], 1)
            self.assertEqual(summary["closeoutStatuses"]["landed_cleanup_deferred"], 1)

    def test_adopt_creates_late_v2_receipt_with_explicit_provenance(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            state = root / "state"
            subprocess.run(["git", "init", "-b", "main", str(repo)], check=True)
            subprocess.run(
                ["git", "-C", str(repo), "config", "user.name", "Test"], check=True
            )
            subprocess.run(
                [
                    "git",
                    "-C",
                    str(repo),
                    "config",
                    "user.email",
                    "test@example.invalid",
                ],
                check=True,
            )
            (repo / "state.txt").write_text("base\n")
            subprocess.run(["git", "-C", str(repo), "add", "state.txt"], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-m", "base"], check=True)
            revision = subprocess.run(
                ["git", "-C", str(repo), "rev-parse", "HEAD"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()

            result = self.run_cli(
                "adopt",
                "--repo",
                str(repo),
                "--task",
                "late-task",
                "--start-revision",
                revision,
                "--task-revision",
                revision,
                "--authority",
                "verify",
                "--state-dir",
                str(state),
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            receipt = json.loads(result.stdout)
            self.assertEqual(receipt["schemaVersion"], 2)
            self.assertTrue(receipt["provenance"]["lateAdopted"])
            self.assertEqual(receipt["provenance"]["startRevision"], revision)
            self.assertEqual(receipt["closeout"]["taskRevisions"], [revision])
            self.assertEqual(receipt["authority"]["mode"], "verify")

            invalid = self.run_cli(
                "adopt",
                "--repo",
                str(repo),
                "--task",
                "late-task",
                "--start-revision",
                revision,
                "--task-revision",
                "missing-task-revision",
                "--state-dir",
                str(state),
            )
            self.assertEqual(invalid.returncode, 2)
            self.assertIn("task revision is not valid", invalid.stderr)

    def test_v2_done_local_completes_without_inventing_a_remote_tip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            receipt = Path(tmp) / "run.json"
            receipt.write_text(
                json.dumps(
                    {
                        "schemaVersion": 2,
                        "runId": "run-local",
                        "task": "local-task",
                        "backend": "git",
                        "status": "active",
                        "startedAt": "2026-08-15T10:00:00Z",
                        "metrics": {"retries": 0, "userCorrections": 0},
                        "closeout": {"status": "active", "taskRevisions": []},
                    }
                )
            )

            result = self.run_cli(
                "complete",
                str(receipt),
                "--outcome",
                "done_local",
                "--local-tip",
                "abc",
                "--task-revision",
                "task-1",
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            updated = json.loads(receipt.read_text())
            self.assertEqual(updated["status"], "complete")
            self.assertEqual(updated["closeout"]["status"], "done_local")
            self.assertIsNone(updated["landing"]["remoteTip"])


if __name__ == "__main__":
    unittest.main()
