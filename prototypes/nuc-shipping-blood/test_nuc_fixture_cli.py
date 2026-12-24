"""Subprocess contracts for the fixture CLI, with no live endpoints or shell replay."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from fixture_driver import FIXTURE_BINARY
from repair_notice_fixture import run_notice_fixture
from test_fixture_driver import RECEIPT, REPAIR_RUN, ROOT, SHA, nuc_repair, timeout_fixture
from test_repair_poll_fixture import AFTER, BEFORE, DISPATCH, CHILD, SUCCESS_JOBS, read_jobs, read_run

BUSY = {"status": 503, "headers": {"Retry-After": "15", "x-incident-pi-admission": "unclaimed"}}
PROBE = {"fix": "zsh-probe-rc", "run": 42, "attempt": 2, "base": SHA}
CLI = Path(__file__).with_name("fixture_cli.py")


def cli(args, document=None):
    return subprocess.run([sys.executable, CLI, *args], input=json.dumps(document), text=True, capture_output=True,
                          timeout=45, env=os.environ | {"PYTHONDONTWRITEBYTECODE": "1"})


def probe_fixture():
    return {"run": REPAIR_RUN, "event": REPAIR_RUN, "main": SHA, "source": "# fixture\n" + nuc_repair.BAD,
            "failed": [nuc_repair.HEALTH], "notifications": [{"status": 200, "body": PROBE}]}


class NucFixtureCliTests(unittest.TestCase):
    def test_shipping_cli_matches_python_offline_receipts_exit_status_and_stderr(self):
        with tempfile.TemporaryDirectory(dir=FIXTURE_BINARY.parent) as directory:
            path = Path(directory) / "oracle-receipt.json"
            for flags in [["--no-deploy"], ["--no-deploy", "--ha-reload"], [], ["--no-deploy", "--recover-orb-pilot"]]:
                path.write_text(json.dumps(RECEIPT))
                args = ["request", "--sha", SHA, "--thread", "fixture", *flags]
                legacy = subprocess.run([sys.executable, ROOT / "scripts/nuc_shipping.py", "--receipt", path, *args],
                                        capture_output=True, text=True, check=False, timeout=5,
                                        env={"PATH": "/nonexistent", "PYTHONDONTWRITEBYTECODE": "1"})
                result = cli(["shipping", "--receipt", "fixture", *args], {"receipt": RECEIPT})
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (legacy.returncode, legacy.stdout, legacy.stderr))
        denied = cli(["shipping", "--receipt", "real-receipt.json", "reconcile"])
        self.assertEqual(denied.returncode, 2)
        self.assertIn("invalid choice", denied.stderr)
        self.assertEqual(denied.stdout, "")
        self.assertEqual(cli(["shipping", "--receipt", "fixture", "request"]).returncode, 2)

    def test_propose_admits_only_bound_reply_after_explicit_unclaimed_backoff(self):
        fixture = probe_fixture()
        fixture["notifications"].insert(0, BUSY | {"seconds": 2})
        result = cli(["repair", "propose"], fixture)
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual(output["proposal"], PROBE)
        self.assertEqual(output["notice_trace"], [{"notice": "probe", "attempt": 0, "at": 0},
                                                 {"notice": "probe", "attempt": 1, "at": 17}])
        fixture["notifications"] = [{"status": 200, "body": PROBE | {"attempt": 3}}]
        refused = cli(["repair", "propose"], fixture)
        self.assertEqual(refused.returncode, 1)
        self.assertIn("Proposal does not match the failed attempt", refused.stderr)
        self.assertEqual(refused.stdout, "")

    def test_verified_rerun_dismisses_only_with_all_required_checks(self):
        fixture = probe_fixture()
        fixture["run"] = REPAIR_RUN | {"run_attempt": 3, "conclusion": "success"}
        fixture["passed"] = ["Fetch, build, activate and verify on the NUC", nuc_repair.HEALTH,
                             "Verify HA-runtime Notion receiver after activation", "Record deployed revision"]
        fixture.pop("notifications")
        result = cli(["repair", "propose"], fixture)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "dismissed")
        fixture["passed"].pop()
        stale = cli(["repair", "propose"], fixture)
        self.assertEqual(stale.returncode, 1)
        self.assertEqual(stale.stderr.strip(), "Superseded attempt")

    def test_historical_replay_uses_only_fixed_in_memory_control_flow(self):
        fixture = probe_fixture()
        historical = 50195390989
        fixture["run"] = REPAIR_RUN | {"id": historical, "run_attempt": 1}
        fixture["source"] = "exit 99\n" + fixture["source"]
        fixture["notifications"] = [{"status": 200, "body": PROBE | {"run": historical, "attempt": 1}}]
        result = cli(["repair", "replay"], fixture)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["cases"], [{"attempted": 0, "exit_code": 1},
            {"attempted": 2, "exit_code": 0}, {"attempted": 2, "exit_code": 22}, {"attempted": 2, "exit_code": 22}])
        fixture["run"]["id"] += 1
        self.assertEqual(cli(["repair", "replay"], fixture).returncode, 1)

    def test_escalation_accepts_only_202_and_never_retries(self):
        fixture = {"event": REPAIR_RUN, "notifications": [BUSY, {"status": 202}]}
        result = cli(["repair", "escalate"], fixture)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Escalation not accepted", result.stderr)
        fixture["notifications"].pop(0)
        result = cli(["repair", "escalate"], fixture)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["notice_trace"], [{"notice": "escalate", "attempt": 0, "at": 0}])

    def test_notice_timeout_or_exhaustion_cannot_be_resent_after_restart(self):
        payload = {"action": "probe", "run": 42, "attempt": 2, "base": SHA}
        for responses, total in [([{"status": 200, "seconds": 115, "body": PROBE}], 1),
                                 ([BUSY] * 9 + [{"status": 200, "body": PROBE}], 9),
                                 ([BUSY | {"headers": {"Retry-After": "15"}}], 1)]:
            with tempfile.TemporaryDirectory(dir=FIXTURE_BINARY.parent) as directory:
                root = Path(directory)
                with self.assertRaisesRegex(ValueError, "do not replay"):
                    run_notice_fixture(root, payload, responses)
                with self.assertRaisesRegex(ValueError, "do not replay"):
                    run_notice_fixture(root, payload, [{"status": 200, "body": PROBE}], now=200)
                self.assertEqual([json.loads(line)["at"] for line in (root / "notices.jsonl").read_text().splitlines()],
                                 list(range(0, 15 * total, 15)))

    def test_release_cli_keeps_incomplete_poll_pending_and_rejects_injected_proof(self):
        fixture = timeout_fixture() | {"event": REPAIR_RUN}
        fixture["events"] = [{"event": "HostProof"}]
        denied = cli(["repair", "release"], fixture)
        self.assertEqual(denied.returncode, 1)
        self.assertIn("requires scripted polling", denied.stderr)
        fixture["events"] = [
            {"event": "Drive", "readback": BEFORE},
            {"event": "CommitReadback", "readback": AFTER | {"parent": SHA, "commit": AFTER["main"]}},
            {"event": "Drive", "readback": AFTER},
            {"event": "DispatchAccepted", "dispatch": DISPATCH, "accepted_at": 100, "readback": AFTER},
            {"event": "Poll", "now": 100, "readback": AFTER, "reads": [read_run(CHILD | {"conclusion": "success"})]},
        ]
        held = cli(["repair", "--trace", "release"], fixture)
        self.assertEqual(held.returncode, 1)
        self.assertIn("Cannot verify host check 77", held.stderr)
        self.assertEqual(json.loads(held.stdout)["journal"]["phase"], "HostUnknown")
        fixture["events"][-1]["reads"].append(read_jobs(SUCCESS_JOBS))
        passed = cli(["repair", "--trace", "release"], fixture)
        self.assertEqual(json.loads(passed.stdout)["journal"]["phase"], "HostVerified")
        self.assertEqual(passed.returncode, 1)  # Still awaiting the named repair and its readback.


if __name__ == "__main__":
    unittest.main()
