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
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
ORACLE = [sys.executable, str(ROOT / "packages/hey/oracle/agent-run")]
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

    def assert_exact_cli(self, args, expected_status):
        env = os.environ | {
            "COLUMNS": "80",
            "XDG_STATE_HOME": str(self.root / "unused"),
        }
        old, new = (invoke(cli, *args, env=env) for cli in (ORACLE, CANDIDATE))
        self.assertEqual(old.returncode, expected_status, old.stderr)
        self.assertEqual(
            (new.returncode, new.stdout, new.stderr),
            (old.returncode, old.stdout, old.stderr),
        )
        return new

    def test_default_width_help_and_cli_errors_are_byte_identical(self):
        for command in (
            [],
            ["start"],
            ["adopt"],
            ["checkpoint"],
            ["complete"],
            ["sweep"],
        ):
            for flag in ("--help", "-h"):
                with self.subTest(command=command, flag=flag):
                    self.assertIn(
                        "usage: agent-run",
                        self.assert_exact_cli([*command, flag], 0).stdout,
                    )
        for args in (
            [],
            ["unknown"],
            ["--unknown"],
            ["--"],
            ["--", "--help"],
            ["--", "start"],
            ["--unknown", "sweep"],
            ["start"],
            ["adopt"],
            ["checkpoint"],
            ["complete"],
            ["start", "--unknown"],
            ["start", "--task=x", "--unknown", "value"],
            ["start", "--task"],
            ["start", "--task", "--help"],
            ["start", "--task=x", "--authority", "wrong"],
            ["adopt", "--sta=x"],
            ["checkpoint", "run.json", "--outcome=done"],
            ["complete", "run.json", "--outcome=local_only", "--local-tip=x"],
            ["sweep", "--commits", "wrong"],
            ["sweep", "--limit"],
            ["sweep", "--json=foo"],
            ["sweep", "--s"],
            ["sweep", "--", "x"],
        ):
            with self.subTest(args=args):
                failure = self.assert_exact_cli(args, 2)
                self.assertEqual(failure.stdout, "")
                self.assertIn(": error:", failure.stderr)
        self.assert_exact_cli(["sweep", "--j", "--commits", "1_0", "--limit=-1"], 0)

    def test_exact_receipt_and_evidence_diagnostics_and_no_mutation(self):
        receipt = self.root / "run 'é'.json"
        evidence = self.root / "evidence.json"
        args = ["complete", receipt, "--local-tip", "r", "--remote-tip", "r"]
        self.assertIn(
            "No such file or directory", self.assert_exact_cli(args, 2).stderr
        )
        receipt.mkdir()
        self.assertIn("Is a directory", self.assert_exact_cli(args, 2).stderr)
        receipt.rmdir()
        for text in (
            "",
            "{broken",
            '{"schemaVersion":2} trailing',
            '{"schemaVersion":"v3"}',
            '{"é":[1\n}',
            '{"schemaVersion" 2}',
            '{"a":"unterminated}',
            r'{"a":"\q"}',
            r'{"a":"\u00l0"}',
            '{"a":"x\t"}',
        ):
            with self.subTest(text=text):
                receipt.write_text(text)
                self.assert_exact_cli(args, 2)
                self.assertEqual(receipt.read_text(), text)

        original = '{"schemaVersion":2}\n'
        receipt.write_text(original)
        evidence_args = [*args, "--evidence-json", evidence]
        self.assert_exact_cli(evidence_args, 2)
        for text in ("{broken", "[]", '{"é": true} trailing'):
            evidence.write_text(text)
            self.assert_exact_cli(evidence_args, 2)
            self.assertEqual(receipt.read_text(), original)

    def test_json_stdout_and_saved_receipt_match_apart_from_clock(self):
        path, evidence = self.root / "run.json", self.root / "evidence.json"
        # Reverse ordering, Unicode including DEL, and a wide integer exercise wire formatting.
        evidence.write_text(
            '{"z": [{"p": 100000000000000000001, "a": "雪"}], "a": "é\\u007f"}'
        )
        initial = '{"custom":{"z":0,"a":1},"schemaVersion":2,"startedAt":"2026-01-01T00:00:00Z"}'
        timestamp = r'"(20[0-9]{2}-[0-9]{2}-[0-9]{2}T[0-9:]+(?:\.[0-9]{6})?Z)"'

        def normalize(text):
            return re.sub(r'("completedAt": )' + timestamp, r'\1"<clock>"', text)

        for right_tip, status in (("a", 0), ("b", 1)):
            results = []
            for cli in (ORACLE, CANDIDATE):
                path.write_text(initial)
                completed = invoke(
                    cli,
                    "complete",
                    path,
                    "--local-tip",
                    "a",
                    "--remote-tip",
                    right_tip,
                    "--evidence-json",
                    evidence,
                    "--retries",
                    "-3",
                    "--error",
                    "é",
                )
                self.assert_receipt(completed, status)
                self.assertRegex(completed.stdout, r'"completedAt": ' + timestamp)
                results.append(
                    (normalize(completed.stdout), normalize(path.read_text()))
                )
            self.assertEqual(*results)
        os.utime(evidence, (1, 1))
        for flags in ([], ["--json"]):
            self.assert_exact_cli(
                [
                    "sweep",
                    "--since-days",
                    "3650",
                    "--state-dir",
                    self.root,
                    "--limit=1",
                    *flags,
                ],
                1,
            )

    def test_safety_differences_from_python_are_deliberate(self):
        path, evidence = self.root / "run.json", self.root / "evidence.json"
        args = ["complete", path, "--local-tip=r", "--remote-tip=r"]
        for raw, message in (
            (b"[]", "receipt JSON must be an object"),
            (b"\xff", "invalid UTF-8"),
        ):
            path.write_bytes(raw)
            old, new = (invoke(cli, *args) for cli in (ORACLE, CANDIDATE))
            self.assertEqual((old.returncode, new.returncode), (1, 2))
            self.assertIn("Traceback", old.stderr)
            self.assertNotIn("Traceback", new.stderr)
            self.assertIn(message, new.stderr)
            self.assertEqual(new.stdout, "")
            self.assertEqual(path.read_bytes(), raw)
        initial = '{"schemaVersion":2}'
        path.write_text(initial)
        os.mkfifo(evidence)
        refused = invoke(CANDIDATE, *args, "--evidence-json", evidence)
        self.assertEqual(refused.returncode, 2)
        self.assertIn("cannot read evidence JSON", refused.stderr)
        self.assertEqual(path.read_text(), initial)

        oversized = self.root / "oversized.json"
        with oversized.open("wb") as handle:
            # Valid JSON plus whitespace, just beyond the native bounded read.
            handle.write(b"{}")
            handle.write(b" " * (16 * 1024 * 1024 - 1))
        oversized_args = [*args, "--evidence-json", oversized]
        rejected = invoke(CANDIDATE, *oversized_args)
        self.assertEqual(rejected.returncode, 2)
        self.assertIn("cannot read evidence JSON", rejected.stderr)
        self.assertEqual(path.read_text(), initial)
        self.assert_receipt(invoke(ORACLE, *oversized_args), 0)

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
