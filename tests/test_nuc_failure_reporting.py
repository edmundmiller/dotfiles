"""Run the failure reporter CLI against a stateful, local GitHub substitute."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SHA = "a" * 40
PREVIOUS = "b" * 40
ACTIVATE = "Build and activate the selected revision with the published-ancestry guard"
CLASSIFY = "Classify and report the rollout"
GATE = "Fail visibly unless the rollout succeeded or had nothing to do"
GITHUB = r'''
import io, json, os, sys, zipfile
from pathlib import Path
from urllib.parse import urlparse
state_file = Path(os.environ["REPORT_FIXTURE"])
state = json.loads(state_file.read_text())
args = sys.argv[1:]
assert args[:3] == ["api", "--hostname", "github.com"], args
path = urlparse(args[3]).path.removeprefix("repos/edmundmiller/dotfiles/")
if "--method" in args:
    body = json.load(sys.stdin)
    if state.get("write_error"):
        sys.exit("write rejected")
    if path == "labels":
        state["labels"].append(body)
        result = body
        if state.get("label_race"):
            state_file.write_text(json.dumps(state))
            sys.exit("Label already created concurrently")
    elif path == "issues":
        assert body["labels"] == ["nuc-deploy-failure"]
        assert any(item["name"] == "nuc-deploy-failure" for item in state["labels"])
        result = body | {"number": len(state["issues"]) + 1, "state": "open",
                         "user": {"login": "github-actions[bot]"},
                         "html_url": "https://github.com/edmundmiller/dotfiles/issues/123"}
        state["issues"].append(result)
    elif path.endswith("/comments"):
        result = body | {"user": {"login": "github-actions[bot]"}}
        state["comments"].append(result)
    else:
        raise AssertionError(path)
    state_file.write_text(json.dumps(state))
elif path == f"actions/runs/{state['run']['id']}":
    result = state["run"]
elif path.endswith("/jobs"):
    assert path == f"actions/runs/{state['run']['id']}/attempts/{state['run']['run_attempt']}/jobs", path
    result = [{"jobs": state["jobs"]}]
elif path.endswith("/artifacts"):
    result = {"artifacts": state.get("artifacts", [])}
elif path == "actions/artifacts/17/zip":
    if state.get("bad_zip"):
        sys.stdout.buffer.write(b"broken")
    else:
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as archive:
            archive.writestr("report.json", json.dumps(state["report"]))
        sys.stdout.buffer.write(data.getvalue())
    sys.exit(0)
elif path == "issues":
    result = [[item for item in state["issues"] if item["state"] == "open"]]
elif path.endswith("/comments"):
    result = [state["comments"]]
elif path == "labels":
    result = [state["labels"]]
else:
    raise AssertionError(path)
print(json.dumps(result))
'''


class FailureReportingTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        gh = self.root / "gh"
        gh.write_text(f"#!{sys.executable}\n{GITHUB}")
        gh.chmod(0o755)
        self.state = {
            "run": {"id": 42, "run_attempt": 2, "path": ".github/workflows/deploy-nuc.yml",
                    "head_sha": SHA, "head_branch": "main", "head_repository": {"full_name": "edmundmiller/dotfiles"},
                    "status": "completed", "conclusion": "failure", "run_started_at": "2026-12-09T12:00:00Z"},
            "jobs": [{"name": "deploy", "conclusion": "failure", "steps": [
                {"name": "Verify HA-runtime email receiver after activation", "conclusion": "failure"}]}],
            "issues": [], "comments": [], "labels": [],
        }
        self.event = {"repository": {"full_name": "edmundmiller/dotfiles"},
                      "workflow_run": {"id": 42, "run_attempt": 2}}

    def run_reporter(self, success=True):
        (self.root / "state.json").write_text(json.dumps(self.state))
        (self.root / "event.json").write_text(json.dumps(self.event))
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts/report_nuc_failure.py")],
            env=os.environ | {"PATH": f"{self.root}{os.pathsep}{os.environ['PATH']}",
                              "REPORT_FIXTURE": str(self.root / "state.json"),
                              "GITHUB_RUN_ID": "42", "GITHUB_RUN_ATTEMPT": "2",
                              "GITHUB_EVENT_PATH": str(self.root / "event.json"),
                              "GITHUB_STEP_SUMMARY": str(self.root / "summary")},
            capture_output=True, text=True, timeout=20,
        )
        self.state = json.loads((self.root / "state.json").read_text())
        if success:
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)
        self.assertNotEqual(result.returncode, 0)

    def busy_report(self):
        self.state["jobs"][0]["steps"] = [
            {"name": ACTIVATE, "conclusion": "failure"},
            {"name": CLASSIFY, "conclusion": "success"},
            {"name": GATE, "conclusion": "success"},
        ]
        self.state["artifacts"] = [{"id": 17, "name": "nuc-rollout-report", "expired": False,
                                    "created_at": "2026-12-09T12:02:00Z", "size_in_bytes": 512}]
        self.state["report"] = {"outcome": "host_busy", "active": PREVIOUS, "previous": PREVIOUS,
                                "private_extra": "PRIVATE_REPORT_CONTENT"}

    def test_creates_labeled_issue_with_attempt_sha_step_and_no_deployment_claim(self):
        self.assertEqual(self.run_reporter()["outcome"], "new_issue")
        issue = self.state["issues"][0]
        self.assertEqual(issue["labels"], ["nuc-deploy-failure"])
        for value in (SHA, "42/attempts/2", "Verify HA-runtime email receiver", "Host state is unverified"):
            self.assertIn(value, issue["body"])

    def test_rollout_reports_before_completion_and_fallback_does_not_duplicate(self):
        source = self.event.pop("workflow_run")
        self.state["run"].update(status="in_progress", conclusion=None)
        self.state["jobs"][0]["conclusion"] = "success"
        self.run_reporter(success=False)
        self.assertEqual(self.state["issues"], [])
        self.state["jobs"][0]["conclusion"] = "failure"
        self.busy_report()
        self.state["jobs"][0]["steps"][0]["name"] = "Verify HA-runtime email receiver after activation"
        self.state["report"].update(outcome="activated_unhealthy", healthReason="ha_down",
                                    unhealthyChangedUnits=[{"Id": "worker.service"}, {"Id": "@PRIVATE.service"}])
        self.assertEqual(self.run_reporter()["outcome"], "new_issue")
        body = self.state["issues"][0]["body"]
        self.assertIn("Home Assistant was inactive", body)
        self.assertIn("worker.service", body)
        self.assertNotIn("PRIVATE", body)
        self.event["workflow_run"] = source
        self.state["run"].update(status="completed", conclusion="failure")
        self.assertEqual(self.run_reporter()["outcome"], "existing_issue")
        self.assertEqual(self.state["comments"], [])

    def test_same_failure_reuses_open_issue_and_deduplicates_each_attempt(self):
        self.run_reporter()
        self.run_reporter()  # Duplicate delivery should not comment.
        self.assertEqual(self.state["comments"], [])
        self.state["run"]["run_attempt"] = self.event["workflow_run"]["run_attempt"] = 3
        self.run_reporter()
        self.run_reporter()  # Duplicate rerun delivery should not comment twice.
        self.assertEqual(len(self.state["issues"]), 1)
        self.assertEqual(len(self.state["comments"]), 1)
        self.assertIn("42/attempts/3", self.state["comments"][0]["body"])
        self.state["run"]["id"] = self.event["workflow_run"]["id"] = 43
        self.run_reporter()  # A new failed dispatch of the same SHA reuses the incident too.
        self.assertEqual(len(self.state["issues"]), 1)
        self.assertEqual(len(self.state["comments"]), 2)
        self.state["issues"][0]["state"] = "closed"
        self.state["run"]["run_attempt"] = self.event["workflow_run"]["run_attempt"] = 4
        self.run_reporter()
        self.assertEqual(len(self.state["issues"]), 2)

    def test_wake_up_failure_and_timeout_without_step_metadata_still_report(self):
        for workflow, conclusion in (("nuc-rollout", "failure"), ("deploy-nuc", "timed_out"),
                                     ("deploy-nuc", "startup_failure")):
            with self.subTest(workflow=workflow):
                self.state["issues"] = []
                self.state["run"].update(path=f".github/workflows/{workflow}.yml", conclusion=conclusion)
                self.state["jobs"] = []
                self.assertEqual(self.run_reporter()["outcome"], "new_issue")
                self.assertIn("No failing job/step metadata", self.state["issues"][-1]["body"])

    def test_success_cancelled_foreign_branch_repo_workflow_and_stale_attempt_do_not_write(self):
        original = self.state["run"].copy()
        for changed in ({"conclusion": "success"}, {"conclusion": "cancelled"}, {"head_branch": "feature"},
                        {"head_repository": {"full_name": "attacker/dotfiles"}},
                        {"path": ".github/workflows/ci.yml"}, {"run_attempt": 3}, {"status": "in_progress"}):
            with self.subTest(changed=changed):
                self.state["run"] = original | changed
                self.assertEqual(self.run_reporter()["outcome"], "ignored")
                self.assertEqual(self.state["issues"], [])

    def test_confirmed_busy_restart_deferral_does_not_open_issue(self):
        self.busy_report()
        self.assertEqual(self.run_reporter()["outcome"], "deferred")
        self.assertEqual(self.state["issues"], [])

    def test_busy_report_cannot_hide_changed_generation_other_failure_or_stale_evidence(self):
        for case in ("changed_generation", "other_failure", "other_job", "stale", "missing", "corrupt", "invalid"):
            with self.subTest(case=case):
                self.busy_report()
                self.state["jobs"] = self.state["jobs"][:1]
                self.state["issues"] = []
                self.state.pop("bad_zip", None)
                if case == "changed_generation":
                    self.state["report"]["active"] = SHA
                elif case == "other_failure":
                    self.state["jobs"][0]["steps"].append({"name": "Upload report", "conclusion": "failure"})
                elif case == "other_job":
                    self.state["jobs"].append({"name": "other", "conclusion": "failure", "steps": []})
                elif case == "stale":
                    self.state["artifacts"][0]["created_at"] = "2026-12-08T12:00:00Z"
                elif case == "missing":
                    self.state["artifacts"] = []
                elif case == "invalid":
                    self.state["report"]["previous"] = None
                else:
                    self.state["bad_zip"] = True
                self.assertEqual(self.run_reporter()["outcome"], "new_issue")
                self.assertNotIn("PRIVATE_REPORT_CONTENT", self.state["issues"][0]["body"])

    def test_concurrent_label_creation_is_read_back_without_losing_issue(self):
        self.state["label_race"] = True
        self.assertEqual(self.run_reporter()["outcome"], "new_issue")
        self.assertEqual(len(self.state["labels"]), 1)
        self.assertEqual(len(self.state["issues"]), 1)

    def test_untrusted_comment_cannot_suppress_failure_update(self):
        self.run_reporter()
        self.state["run"]["run_attempt"] = self.event["workflow_run"]["run_attempt"] = 3
        self.state["comments"] = [{"body": "<!-- nuc-failure-attempt:42/attempts/3 -->",
                                   "user": {"login": "someone-else"}}]
        self.run_reporter()
        self.assertEqual(len(self.state["comments"]), 2)
        self.assertIn("Verify HA-runtime email", self.state["comments"][-1]["body"])

    def test_write_failure_is_visible_instead_of_claiming_notification(self):
        self.state["write_error"] = True
        self.run_reporter(success=False)
        self.assertEqual(self.state["issues"], [])


if __name__ == "__main__":
    unittest.main()
