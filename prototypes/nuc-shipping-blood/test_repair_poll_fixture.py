"""Compare virtual host polling with the legacy cadence and test restart fences."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from fixture_driver import FIXTURE_BINARY, run_repair_release_fixture
from test_fixture_driver import MOVED, REPAIR_RUN, SHA, TIMEOUT_FIXED, TIMEOUT_ORIGINAL, nuc_repair, timeout_fixture


CHILD_ID = 77
DISPATCH = {"workflow_run_id": CHILD_ID, "expected_sha": MOVED}
CHILD = REPAIR_RUN | {"id": CHILD_ID, "head_sha": MOVED, "display_title": f"Check NUC probe {MOVED}"}
RUNNING = CHILD | {"status": "in_progress", "conclusion": None}
SUCCEEDED = CHILD | {"conclusion": "success"}
SUCCESS_JOBS = {"total_count": 1, "jobs": [{"name": "deploy", "conclusion": "success", "steps": [
    {"name": "Fetch, build, activate and verify on the NUC", "conclusion": "success"}]}]}
BEFORE = {"main": SHA, "source": TIMEOUT_ORIGINAL, "latest_attempt": 2}
AFTER = {"main": MOVED, "source": TIMEOUT_FIXED, "latest_attempt": 2}


def read_run(body, **details):
    return {"read": "read-run", "body": body, **details}


def read_jobs(body):
    return {"read": "read-jobs", "body": body}


class RepairPollFixtureTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir=FIXTURE_BINARY.parent)
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.admission = timeout_fixture()

    def deliver(self, *events):
        return run_repair_release_fixture(self.root, {"admission": self.admission, "events": events})

    def deliver_fresh_process(self, *events):
        code = """
import json, sys
from pathlib import Path
from fixture_driver import run_repair_release_fixture
print(json.dumps(run_repair_release_fixture(Path(sys.argv[1]), json.load(sys.stdin))))
"""
        result = subprocess.run([sys.executable, "-c", code, str(self.root)], cwd=FIXTURE_BINARY.parent.parent,
                                input=json.dumps({"admission": self.admission, "events": events}), text=True,
                                capture_output=True, timeout=10, check=True)
        return json.loads(result.stdout)

    def open_child(self, *, accept=True):
        events = [
            {"event": "Drive", "readback": BEFORE},
            {"event": "CommitReadback", "readback": AFTER | {"parent": SHA, "commit": MOVED}},
            {"event": "Drive", "readback": AFTER},
        ]
        if accept:
            events.append({"event": "DispatchAccepted", "dispatch": DISPATCH, "accepted_at": 100, "readback": AFTER})
        result = self.deliver(*events)
        self.assertEqual([write["write"] for write in result["writes"]], ["PublishSource", "HostDispatch"])

    def poll(self, now, *reads, **controls):
        return {"event": "Poll", "now": now, "readback": AFTER, "reads": reads} | controls

    def test_successful_poll_cadence_matches_legacy(self):
        ticks = [100]
        run_reads = []
        encountered = iter([RUNNING, SUCCEEDED])

        def api(endpoint, payload=None):
            if payload:
                self.assertEqual(payload["inputs"], {"operation": "repair-service", "expected_sha": MOVED})
                return DISPATCH
            run_reads.append((endpoint, ticks[0]))
            return next(encountered)

        def sleep(seconds):
            ticks[0] += seconds

        with (patch.object(nuc_repair, "api", api), patch.object(nuc_repair, "steps", return_value=[
                "Fetch, build, activate and verify on the NUC"]),
              patch.object(nuc_repair, "time") as clock):
            clock.monotonic.side_effect = lambda: ticks[0]
            clock.sleep.side_effect = sleep
            nuc_repair.check_host(MOVED, "repair-service")

        self.open_child()
        result = self.deliver(self.poll(100, read_run(RUNNING), read_run(SUCCEEDED), read_jobs(SUCCESS_JOBS)))
        self.assertEqual(result["journal"]["phase"], "HostVerified")
        trace = result["results"][0]["poll"]["trace"]
        self.assertEqual([(e["endpoint"], e["at"]) for e in trace if e.get("read") == "read-run"], run_reads)
        self.assertEqual([e for e in trace if "wait" in e], [{"wait": 10, "at": 100}])
        self.assertEqual(trace[-1]["endpoint"], "repos/edmundmiller/dotfiles/actions/runs/77/attempts/2/jobs?per_page=100")

    def test_restart_keeps_poll_window_and_only_explicit_readback_after_deadline(self):
        self.open_child()
        interrupted = self.deliver_fresh_process(self.poll(1515, read_run(RUNNING), interrupt_after=1))
        self.assertEqual(interrupted["results"][0]["poll"]["now"], 1525)
        self.assertEqual(interrupted["journal"]["child_started_at"], 100)
        backwards = self.deliver(self.poll(1515))
        self.assertIn("clock moved backwards", backwards["results"][0]["diagnostic"])
        expired = self.deliver_fresh_process(self.poll(1525, read_run(RUNNING, seconds=1), read_run(RUNNING)))
        self.assertEqual(expired["results"][0]["poll"]["now"], 1540)
        self.assertIn("Host check 77 is unfinished", expired["results"][0]["diagnostic"])
        self.assertEqual([e["budget"] for e in expired["results"][0]["poll"]["trace"] if "read" in e], [15, 4])
        later = self.deliver(self.poll(2000, read_run(SUCCEEDED), read_jobs(SUCCESS_JOBS)))
        self.assertEqual(later["results"][0]["poll"]["trace"], [])
        self.assertEqual(later["journal"]["phase"], "HostUnknown")
        reconciled = self.deliver(self.poll(2000, read_run(SUCCEEDED), read_jobs(SUCCESS_JOBS), event="ReconcileHost"))
        self.assertEqual(reconciled["journal"]["phase"], "HostVerified")
        self.assertEqual([write["write"] for write in reconciled["writes"]], ["PublishSource", "HostDispatch"])

    def test_ambiguous_dispatch_without_id_never_polls_or_writes_again(self):
        self.open_child(accept=False)
        result = self.deliver(self.poll(110, read_run(SUCCEEDED), read_jobs(SUCCESS_JOBS)), {"event": "Drive", "readback": AFTER})
        self.assertIn("Dispatch outcome unknown", result["results"][0]["diagnostic"])
        self.assertEqual(result["results"][0]["poll"]["trace"], [])
        self.assertEqual([write["write"] for write in result["writes"]], ["PublishSource", "HostDispatch"])

    def test_read_timeout_wrong_id_and_incomplete_jobs_never_earn_credit(self):
        self.open_child()
        for time, frames, diagnostic in [
            (100, [read_run(SUCCEEDED, seconds=31)], "Cannot read host check 77"),
            (131, [read_run(SUCCEEDED | {"id": 78})], "identity mismatch"),
            (131, [read_run(SUCCEEDED), read_jobs({"total_count": 2, "jobs": SUCCESS_JOBS["jobs"]})], "Host recovery unconfirmed"),
            (131, [read_run(SUCCEEDED)], "Cannot verify host check 77"),
        ]:
            result = self.deliver(self.poll(time, *frames))
            self.assertIn(diagnostic, result["results"][0]["diagnostic"])
            self.assertEqual(result["journal"]["phase"], "HostUnknown")
            self.assertEqual(len(result["writes"]), 2)


if __name__ == "__main__":
    unittest.main()