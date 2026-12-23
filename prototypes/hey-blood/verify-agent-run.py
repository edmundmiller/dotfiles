#!/usr/bin/env -S uv run --script
# /// script
# dependencies = []
# ///
"""Run the unchanged agent-run tests against Blood and compare both CLIs."""

import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
ORACLE = [sys.executable, str(ROOT / "bin/agent-run")]
EXISTING = runpy.run_path(str(ROOT / "tests/test_agent_run.py"))
CANDIDATE: list[str] = []


def invoke(command, *args, cwd=ROOT, env=None):
    return subprocess.run(
        [*command, *map(str, args)],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
    )


class NativeAgentRunTests(EXISTING["AgentRunTests"]):
    """Exercise the unmodified independent expectations through the native CLI."""

    def run_cli(self, *args, cwd=None, env=None):
        return invoke(CANDIDATE, *args, cwd=cwd or ROOT, env=env)


class AgentRunCompatibility(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="agent-run-compare-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def assert_receipt(self, result, code):
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertEqual(len(result.stdout.splitlines()), 1)
        return json.loads(result.stdout)

    def test_create_and_read_each_others_receipts(self):
        repo = self.root / "git with é & spaces"
        subprocess.run(["git", "init", "-q", "-b", "main", repo], check=True)
        env = os.environ | {"XDG_STATE_HOME": str(self.root / "xdg")}
        created = []
        for creator, reader in ((ORACLE, CANDIDATE), (CANDIDATE, ORACLE)):
            started = self.assert_receipt(
                invoke(
                    creator,
                    "start",
                    "--repo",
                    repo,
                    "--task",
                    "one\né",
                    "--authority",
                    "local-only",
                    env=env,
                ),
                0,
            )
            run_id = started.pop("runId")
            timestamp = started.pop("startedAt")
            path = Path(started.pop("receiptPath"))
            self.assertRegex(run_id, r"^[0-9]{8}T[0-9]{6}Z-[a-f0-9]{12}$")
            self.assertRegex(timestamp, r"^[0-9-]+T[0-9:]+(?:\.[0-9]+)?Z$")
            key = hashlib.sha256(os.fsencode(repo)).hexdigest()[:12]
            self.assertEqual(
                path, self.root / "xdg/dotfiles-agent-runs" / key / f"{run_id}.json"
            )
            disk = json.loads(path.read_text())
            self.assertEqual(
                disk,
                started
                | {"runId": run_id, "startedAt": timestamp, "receiptPath": str(path)},
            )
            os.chmod(path, 0o600)
            finished = self.assert_receipt(
                invoke(
                    reader,
                    "complete",
                    path,
                    "--outcome",
                    "done_local",
                    "--local-tip=sha",
                    "--retries",
                    "-1",
                    "--task-revision",
                    "a",
                    "--task-revision",
                    "b",
                ),
                0,
            )
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(finished["authority"], {"mode": "local-only"})
            self.assertEqual(
                finished["closeout"],
                {"status": "done_local", "taskRevisions": ["a", "b"], "evidence": {}},
            )
            self.assertEqual(finished["metrics"]["retries"], -1)
            self.assertEqual(json.loads(path.read_text()), finished)
            created.append(started)
        self.assertEqual(*created)

    @unittest.skipUnless(shutil.which("jj"), "jj is not installed")
    def test_jj_workspace_creation_failure_does_not_issue_receipt(self):
        repo = self.root / "repo"
        config = self.root / "jj.toml"
        config.write_text('[user]\nname="Tester"\nemail="test@example.invalid"\n')
        env = os.environ | {"JJ_CONFIG": str(config)}
        subprocess.run(
            ["jj", "git", "init", repo],
            env=env,
            check=True,
            capture_output=True,
            timeout=20,
        )
        destination, state = self.root / "occupied", self.root / "receipts"
        destination.write_text("belongs to this fixture\n")
        args = [
            "start",
            "--task",
            "occupied destination",
            "--repo",
            repo,
            "--workspace",
            destination,
            "--state-dir",
            state,
        ]
        old, new = (invoke(cli, *args, env=env) for cli in (ORACLE, CANDIDATE))
        self.assertNotEqual(old.returncode, 0)
        self.assertEqual(new.returncode, old.returncode)
        self.assertEqual(new.stderr, old.stderr)
        self.assertIn("Destination path exists", new.stderr)
        self.assertEqual((old.stdout, new.stdout), ("", ""))
        self.assertEqual(destination.read_text(), "belongs to this fixture\n")
        self.assertFalse(state.exists())

    def test_mutations_match_for_v1_v2_and_keep_unknown_fields(self):
        path = self.root / "run.json"
        evidence = self.root / "evidence.txt"
        evidence.write_text(
            '{"n":123456789012345678901234567890,"nested":{"text":"é"}}\n'
        )
        for version in (1, 2):
            for command, flags, code in (
                ("checkpoint", ["--outcome", "pr_merge_pending", "--error", "wait"], 0),
                ("complete", ["--outcome", "done_local", "--local-tip", "a"], 0),
                ("complete", ["--local-tip", "a", "--remote-tip", "a"], 0),
                ("complete", ["--local-tip", "a", "--remote-tip", "b"], 1),
                ("complete", ["--local-tip=", "--remote-tip="], 1),
            ):
                with self.subTest(schema=version, command=command, flags=flags):
                    base = {
                        "schemaVersion": version,
                        "status": "complete",
                        "completedAt": "old",
                        "vcs": {"commitId": "base"},
                        "metadata": {"huge": 10**40},
                    }
                    outputs = []
                    for cli in (ORACLE, CANDIDATE):
                        path.write_text(json.dumps(base, indent=2))
                        result = self.assert_receipt(
                            invoke(
                                cli,
                                command,
                                path,
                                *flags,
                                "--evidence-json",
                                evidence,
                                "--task-revision",
                                "target",
                            ),
                            code,
                        )
                        self.assertEqual(result, json.loads(path.read_text()))
                        self.assertEqual(result["metadata"], base["metadata"])
                        if command == "checkpoint":
                            self.assertNotIn("completedAt", result)
                            result.pop("updatedAt")
                        else:
                            result.pop("completedAt")
                        outputs.append(result)
                    self.assertEqual(*outputs)

    def test_failures_preserve_receipt_and_compare_diagnostics(self):
        path = self.root / "run.json"
        malformed = self.root / "evidence.txt"
        malformed.write_text("{broken")
        for raw, expected in (
            ('{"schemaVersion":42}', "unsupported receipt schema: 42"),
            ('{"schemaVersion":2}', f"cannot read evidence JSON {malformed}:"),
            ('{"schemaVersion":2} trailing', f"cannot read receipt {path}:"),
        ):
            for cli in (ORACLE, CANDIDATE):
                with self.subTest(raw=raw, cli=cli):
                    path.write_text(raw)
                    result = invoke(
                        cli,
                        "complete",
                        path,
                        "--local-tip",
                        "a",
                        "--remote-tip",
                        "a",
                        "--evidence-json",
                        malformed,
                    )
                    self.assertEqual(result.returncode, 2)
                    self.assertEqual(result.stdout, "")
                    self.assertTrue(result.stderr.startswith(expected), result.stderr)
                    self.assertEqual(path.read_text(), raw)
        result = [
            invoke(cli, "start", "--task", "missing", "--repo", self.root / "absent")
            for cli in (ORACLE, CANDIDATE)
        ]
        self.assertEqual([r.returncode for r in result], [2, 2])
        self.assertEqual(result[0].stderr, result[1].stderr)
        for cli in (ORACLE, CANDIDATE):
            for flags, token in (
                (["start"], "--task"),
                (["sweep", "--limit", "bad"], "--limit"),
                (["start", "--task", "a", "--authority", "wrong"], "--authority"),
            ):
                refused = invoke(cli, *flags)
                self.assertEqual(refused.returncode, 2)
                self.assertEqual(refused.stdout, "")
                self.assertIn(token, refused.stderr)

    def test_sweep_orders_before_filter_and_counts_malformed_records(self):
        state = self.root / "state"
        state.mkdir()
        active = {
            "schemaVersion": 2,
            "startedAt": "2026-01-01T00:00:00+00:00",
            "status": "active",
        }
        failed = active | {
            "status": "false_done",
            "error": "e",
            "metrics": {"retries": 3},
        }
        for i, (name, contents) in enumerate(
            (
                ("failed", json.dumps(failed)),
                ("old", json.dumps(active | {"startedAt": "1970-01-01T00:00:00Z"})),
                ("broken", "{invalid"),
                ("active", json.dumps(active)),
            )
        ):
            item = state / f"{name}.json"
            item.write_text(contents)
            os.utime(item, (100 + i, 100 + i))
        for limit, expected in (
            ("1", (0, 1, 0, 0)),
            ("2", (1, 1, 0, 1)),
            ("4", (1, 2, 1, 1)),
        ):
            args = [
                "sweep",
                "--state-dir",
                state,
                "--commits",
                limit,
                "--since-days",
                "3650",
            ]
            for flags in ([], ["--json"]):
                old, new = (invoke(cli, *args, *flags) for cli in (ORACLE, CANDIDATE))
                self.assertEqual(
                    (new.returncode, new.stderr), (old.returncode, old.stderr)
                )
                if flags:
                    summary = json.loads(new.stdout)
                    self.assertEqual(summary, json.loads(old.stdout))
                    self.assertEqual(
                        (
                            new.returncode,
                            summary["runs"],
                            summary["falseDone"],
                            summary["invalidReceipts"],
                        ),
                        expected,
                    )
                else:
                    self.assertEqual(new.stdout, old.stdout)
        # The oracle raises on these structural types; the native CLI must not
        # lose valid neighbors or mutate a bad receipt in order to continue.
        for name, raw in (
            ("array", "[]"),
            ("null", "null"),
            ("metrics", json.dumps(active | {"metrics": {"retries": []}})),
            ("closeout", json.dumps(active | {"closeout": False})),
        ):
            (state / f"{name}.json").write_text(raw)
        result = invoke(
            CANDIDATE, "sweep", "--state-dir", state, "--since-days", "3650", "--json"
        )
        summary = self.assert_receipt(result, 1)
        self.assertEqual(
            (summary["runs"], summary["invalidReceipts"], summary["errors"]), (2, 5, 1)
        )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: verify-agent-run.py PATH_TO_AGENT_RUN_BLOOD")
    CANDIDATE = [str(Path(sys.argv[1]).resolve(strict=True))]
    unittest.main(argv=[sys.argv[0]], verbosity=2)
