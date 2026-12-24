"""Loopback-only HTTP and workflow-file checks for the unswitched repair CLI."""
import base64
import hashlib
import json
import os
import shutil
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from test_fixture_driver import (FIXTURE_BINARY, MOVED, REPAIR_RUN, SHA, TIMEOUT_FIXED, TIMEOUT_ORIGINAL,
                                 TIMEOUT_PATH, nuc_repair, nuc_service_repair, timeout_fixture)

PROPOSAL = {"fix": "zsh-probe-rc", "run": 42, "attempt": 2, "base": SHA}


class RepairHttpTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir=FIXTURE_BINARY.parent)
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.journal = self.root / "journal"
        self.journal.mkdir(mode=0o700)
        self.head = SHA
        self.events = []
        self.source = {SHA: "exit 99\n" + nuc_repair.BAD}
        self.run = REPAIR_RUN.copy()
        self.proposal = PROPOSAL.copy()
        self.drop_notice = False
        self.busy_once = False
        self.drop_dispatch = False
        self.expired = False
        self.child = {}
        self.failed_jobs = None
        self.commit_files = []
        self.files = {}
        self.parents = {}
        self.service_publications = False
        self.log_redirect = False
        self.probe_log = b"service fixture log"
        fixture = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def reply(self, value, status=200):
                self.send_response(status)
                self.end_headers()
                self.wfile.write(json.dumps(value).encode())

            def do_GET(self):
                url = urlsplit(self.path)
                path = url.path
                if path.endswith("/logs"):
                    if fixture.log_redirect:
                        self.send_response(302)
                        self.send_header("Location", f"http://127.0.0.1:{self.server.server_port}/signed-log?signature=fake")
                        self.end_headers()
                    else:
                        self.send_response(200)
                        self.end_headers()
                        self.wfile.write(fixture.probe_log)
                elif path == "/signed-log":
                    fixture.events.append(("signed-log", self.headers.get("Authorization")))
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b"service fixture log")
                elif path == "/oidc":
                    fixture.events.append(("OIDC", parse_qs(url.query)["audience"][0]))
                    self.reply({"value": "fake-incident-token"}, 401 if fixture.expired else 200)
                elif path.endswith("/git/ref/heads/main"):
                    self.reply({"object": {"sha": fixture.head}})
                elif "/contents/" in path:
                    sha = parse_qs(url.query)["ref"][0]
                    name = path.split("/contents/", 1)[1]
                    if fixture.service_publications:
                        fixture.events.append(("service-read", name))
                    source = (fixture.files.get((sha, name)) if fixture.service_publications else fixture.source[sha])
                    self.reply({"content": base64.b64encode(source.encode()).decode()} if source is not None else {},
                               200 if source is not None else 404)
                elif path.endswith("/jobs"):
                    run_id = int(path.split("/runs/")[1].split("/")[0])
                    if run_id == 42 and fixture.failed_jobs is not None:
                        self.reply({"total_count": len(fixture.failed_jobs), "jobs": fixture.failed_jobs})
                        return
                    steps = ([{"name": nuc_repair.HEALTH, "conclusion": "failure"}] if run_id in (42, 50195390989)
                             else [{"name": nuc_repair.ACTIVE, "conclusion": "success"}, {"name": nuc_repair.HEALTH, "conclusion": "success"}])
                    if run_id >= 70 and fixture.service_publications:
                        steps.append({"name": "Fetch, build, activate and verify on the NUC", "conclusion": "success"})
                    self.reply({"total_count": 1, "jobs": [{"name": "deploy", "id": 1, "conclusion": "success", "steps": steps}]})
                elif "/git/commits/" in path:
                    sha = path.rsplit("/", 1)[1]
                    self.reply({"parents": [{"sha": fixture.parents.get(sha, SHA)}]})
                elif "/commits/" in path:
                    fixture.events.append(("commit-files",))
                    self.reply({"files": fixture.commit_files})
                elif path.endswith(("/runs/42", "/50195390989/attempts/1")):
                    self.reply(fixture.run)
                elif "/runs/" in path:
                    self.reply(fixture.child[int(path.rsplit("/", 1)[1])])
                else:
                    self.reply({}, 404)

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                payload = json.loads(body)
                if self.path == "/nuc":
                    fixture.events.append(("notice", payload, hashlib.sha256(body).hexdigest()))
                    if fixture.busy_once:
                        fixture.busy_once = False
                        self.send_response(503)
                        self.send_header("Retry-After", "15")
                        self.send_header("X-Incident-Pi-Admission", "unclaimed")
                        self.end_headers()
                    elif fixture.drop_notice:
                        self.close_connection = True
                    else:
                        self.reply(fixture.proposal, 202 if payload["action"] == "escalate" else 200)
                elif self.path.endswith("/dispatches"):
                    fixture.events.append(("dispatch", payload))
                    if fixture.drop_dispatch:
                        self.close_connection = True
                        return
                    run_id = 70 + len(fixture.child)
                    sha = payload["inputs"]["expected_sha"]
                    fixture.child[run_id] = REPAIR_RUN | {"id": run_id, "head_sha": sha, "display_title": f"Check NUC probe {sha}", "conclusion": "success"}
                    self.reply({"workflow_run_id": run_id})
                elif self.path == "/graphql":
                    item = payload["variables"]["input"]
                    fixture.events.append(("publish", item["expectedHeadOid"]))
                    if item["expectedHeadOid"] != fixture.head:
                        self.reply({}, 409)
                        return
                    parent = fixture.head
                    revision = MOVED if parent == SHA else "c" * 40
                    fixture.head = revision
                    change = item["fileChanges"]["additions"][0]
                    source = base64.b64decode(change["contents"]).decode()
                    if fixture.service_publications:
                        fixture.files.update({(revision, name): value for (sha, name), value in list(fixture.files.items()) if sha == parent})
                        fixture.files[revision, change["path"]] = source
                        fixture.parents[revision] = parent
                    else:
                        fixture.source[revision] = source
                    self.reply({"data": {"createCommitOnBranch": {"commit": {"oid": revision}}}})
                else:
                    self.reply({}, 404)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        origin = f"http://127.0.0.1:{server.server_port}"
        self.env = {"PATH": os.environ["PATH"], "PYTHONDONTWRITEBYTECODE": "1", "GH_TOKEN": "fake-github-token",
                    "NUC_TEST_GITHUB_API": origin, "NUC_TEST_INCIDENT_API": origin, "ACTIONS_ID_TOKEN_REQUEST_URL": origin + "/oidc?test=1",
                    "ACTIONS_ID_TOKEN_REQUEST_TOKEN": "fake-oidc-token", "GITHUB_EVENT_PATH": str(self.root / "event.json"),
                    "GITHUB_OUTPUT": str(self.root / "output"), "GITHUB_ENV": str(self.root / "env"), "RUNNER_TEMP": str(self.root),
                    "NUC_REPAIR_JOURNAL_DIR": str(self.journal)}
        (self.root / "event.json").write_text(json.dumps({"workflow_run": REPAIR_RUN}))
        (self.root / "proposal.json").write_text(json.dumps(PROPOSAL))

    def cli(self, command, *, journal=True, path="/nonexistent"):
        env = self.env | {"PATH": path}
        if not journal:
            env.pop("NUC_REPAIR_JOURNAL_DIR")
        return subprocess.run([FIXTURE_BINARY, "repair", command], env=env, text=True, capture_output=True, timeout=24)

    def test_replay_is_journal_free_and_executes_only_fixed_stubbed_fragments(self):
        self.run.update(id=50195390989, run_attempt=1)
        self.proposal.update(run=50195390989, attempt=1)
        result = self.cli("replay", journal=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Historical failure reproduced", result.stdout)
        self.assertEqual([row[0] for row in self.events], ["OIDC", "notice"])
        self.assertEqual(self.events[0][1], "incident-pi:" + self.events[1][2])
        self.assertEqual(list(self.journal.iterdir()), [])

    def test_writer_commands_fail_closed_without_journal(self):
        for command in ["propose", "release", "escalate"]:
            result = self.cli(command, journal=False)
            self.assertEqual(result.returncode, 1)
            self.assertIn("NUC_REPAIR_JOURNAL_DIR", result.stderr)
        self.assertEqual(self.events, [])

    def test_expired_oidc_and_lost_notice_response_do_not_leak_or_replay(self):
        self.expired = True
        result = self.cli("propose")
        self.assertIn("OIDC token unavailable", result.stderr)
        self.assertNotIn("fake-", result.stderr)
        self.expired = False
        self.drop_notice = True
        for _ in range(2):
            result = self.cli("propose")
            self.assertIn(f"terminal-unknown; do not replay: edmundmiller/dotfiles/42/2/notice-probe/{SHA}", result.stderr)
        self.assertEqual([row[0] for row in self.events], ["OIDC", "OIDC", "notice"])
        self.assertFalse((self.root / "output").exists())

    def test_propose_writes_the_same_proposal_and_actions_output(self):
        result = self.cli("propose")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads((self.root / "proposal.json").read_text()), PROPOSAL)
        self.assertEqual((self.root / "output").read_text(), "fix=zsh-probe-rc\n")

    def test_signed_log_redirect_never_forwards_bearer_auth(self):
        self.log_redirect = True
        result = self.cli("propose")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([row for row in self.events if row[0] == "signed-log"], [("signed-log", None)])

    def test_health_failure_signature_is_written_and_sent_to_escalation(self):
        self.probe_log = b"2026-01-01T00:00:00Z gatus:8084 HTTP 200\n2026-01-01T00:00:00Z ha-monitor:8124 HTTP 503\r\n"
        self.assertEqual(self.cli("propose").returncode, 0)
        signature = nuc_repair.health_signature
        from unittest.mock import patch
        with patch.object(nuc_repair, "jobs", return_value=[{"steps": [{"name": nuc_repair.HEALTH, "conclusion": "failure"}]}]), \
             patch.object(nuc_repair, "job_log", return_value=self.probe_log.decode()):
            expected = signature(self.run)
        self.assertEqual((self.root / "env").read_text(), f"NUC_FAILURE_SIGNATURE={expected}\n")
        self.env["NUC_FAILURE_SIGNATURE"] = expected
        result = self.cli("escalate")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.events[-1][1]["signature"], expected)

    def test_lost_host_response_blocks_process_reentry(self):
        self.drop_dispatch = True
        for _ in range(2):
            result = self.cli("release")
            self.assertIn(f"terminal-unknown; do not replay: edmundmiller/dotfiles/42/2/repair-before/{SHA}", result.stderr)
        self.assertEqual([row[0] for row in self.events], ["dispatch"])

    def test_probe_release_checks_both_children_and_cas_publishes_once(self):
        result = self.cli("release")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), f"Verified probe repair {MOVED}")
        self.assertEqual(self.cli("release").returncode, 0)
        self.assertEqual(self.events, [
            ("dispatch", {"ref": "main", "inputs": {"operation": "repair-before", "expected_sha": SHA}, "return_run_details": True}),
            ("publish", SHA),
            ("dispatch", {"ref": "main", "inputs": {"operation": "repair-after", "expected_sha": MOVED}, "return_run_details": True}),
        ])
    def test_ci_gate_only_failure_stops_before_logs_or_source_selection(self):
        for conclusion in ("failure", "timed_out", "startup_failure"):
            with self.subTest(conclusion=conclusion):
                self.failed_jobs = [{"id": 17, "name": "wait-for-ci", "conclusion": conclusion, "steps": [
                    {"name": "Wait for exact-main CI in GitHub", "conclusion": conclusion}]},
                    {"id": 18, "name": "deploy", "conclusion": "skipped", "steps": []}]
                self.service_publications = True
                self.log_redirect = True
                result = self.cli("propose")
                self.assertEqual(result.returncode, 1)
                self.assertIn("CI gate failed before host access", result.stderr)
                self.assertEqual(self.events, [])

    def test_service_release_compares_to_oracle_and_records_only_after_verification(self):
        nix = shutil.which("nix-instantiate")
        if nix is None:
            self.skipTest("parse-only nix-instantiate is required for service admission")
        self.service_publications = True
        self.failed_jobs = [{"id": 1, "name": "deploy", "conclusion": "failure", "steps": [
            {"name": nuc_repair.ACTIVE, "conclusion": "failure"}]}]
        self.probe_log = b"example.service: start operation timed out"
        self.commit_files = [{"filename": TIMEOUT_PATH, "status": "modified"}]
        self.files = {(SHA, TIMEOUT_PATH): TIMEOUT_ORIGINAL, (SHA, nuc_repair.WORKFLOW): self.source[SHA]}
        self.proposal = timeout_fixture()["proposal"]
        scope = nuc_service_repair.scope(TIMEOUT_PATH, TIMEOUT_ORIGINAL, "service-start-timeout")
        expected, name = nuc_service_repair.admit(TIMEOUT_ORIGINAL, scope, self.proposal["candidate"])
        self.assertEqual(expected, TIMEOUT_FIXED)
        result = self.cli("propose", path=str(Path(nix).parent))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads((self.root / "proposal.json").read_text()), self.proposal)
        self.assertEqual((self.root / "output").read_text(), "fix=sandbox\n")
        result = self.cli("release", path=str(Path(nix).parent))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), f"Verified and named service repair {name} {MOVED} {self.head}")
        self.assertEqual(self.files[self.head, TIMEOUT_PATH], expected)
        record = json.loads(self.files[self.head, f".github/incident-pi-repairs/{name}.json"])
        self.assertEqual(record, {"name": name, "path": TIMEOUT_PATH, "source": SHA, "repair": MOVED,
                                  "before": hashlib.sha256(TIMEOUT_ORIGINAL.encode()).hexdigest(),
                                  "after": hashlib.sha256(expected.encode()).hexdigest(), "failedRun": 42})
        self.assertEqual([row[0] for row in self.events if row[0] in {"dispatch", "publish"}],
                         ["publish", "dispatch", "publish"])

    def test_explicit_unclaimed_503_waits_and_retries_the_same_notice(self):
        self.busy_once = True
        started = time.monotonic()
        result = self.cli("propose")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertGreaterEqual(time.monotonic() - started, 14)
        self.assertEqual([row[0] for row in self.events], ["OIDC", "notice", "notice"])
        self.assertEqual(self.events[1], self.events[2])
        self.assertEqual(json.loads((self.root / "proposal.json").read_text()), PROPOSAL)
