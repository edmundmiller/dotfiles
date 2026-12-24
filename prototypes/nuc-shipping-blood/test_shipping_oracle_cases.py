"""Run the original CLI-oriented shipping cases unchanged against Blood HTTP."""
import json
import os
import signal
import subprocess
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from test_fixture_driver import FIXTURE_BINARY, ROOT

sys.path.insert(0, str(ROOT / "tests"))
import test_nuc_shipping as oracle  # noqa: E402


class BloodShippingOracleCases(oracle.NucShippingTests):
    def setUp(self):
        super().setUp()
        test = self
        self.interruptible_process = None

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def json_reply(self, value, status=200):
                self.send_response(status)
                self.end_headers()
                self.wfile.write(json.dumps(value).encode())

            def state(self):
                return json.loads((test.root / "github.json").read_text())

            def do_GET(self):
                state = self.state()
                path = urlsplit(self.path).path
                if state.get("auth_error"):
                    self.json_reply({"message": "authentication unavailable"}, 401)
                elif path == "/user":
                    self.json_reply({"login": "shipper"})
                elif path.endswith("/git/ref/heads/main"):
                    self.json_reply({"object": {"sha": state["main"]}})
                elif path.endswith("/deploy-nuc.yml/runs"):
                    self.json_reply({"workflow_runs": state.get("deploy_runs", [])})
                else:
                    self.json_reply({}, 404)

            def do_POST(self):
                state = self.state()
                if not self.path.endswith("/deploy-nuc.yml/dispatches") or state.get("auth_error"):
                    self.json_reply({}, 403)
                    return
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                inputs = {"expected_sha": oracle.SHA, "preserve_ha": "true" if state.get("preserve_ha") else "false"}
                for flag in ("orb_pilot", "recover_orb_pilot", "ha_monitor"):
                    if state.get(flag):
                        inputs[flag] = "true"
                if payload != {"ref": "main", "inputs": inputs}:
                    self.json_reply({}, 400)
                    return
                with (test.root / "dispatches").open("a") as output:
                    print(json.dumps(payload), file=output)
                # Only this test's explicit fresh Popen is ever eligible for a signal.
                if state.get("kill_owner") and test.interruptible_process is not None:
                    test.interruptible_process.send_signal(signal.SIGKILL)
                if state.get("kill_owner") or state.get("dispatch_error"):
                    self.close_connection = True
                    return
                self.send_response(204)
                self.end_headers()

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.env.update(NUC_TEST_GITHUB_API=f"http://127.0.0.1:{server.server_port}", GH_TOKEN="disposable")

    def cli(self, *args):
        command = [FIXTURE_BINARY, "shipping", "--receipt", self.receipt, *args]
        if not self.github.get("kill_owner"):
            return subprocess.run(command, env=self.env, capture_output=True, text=True, timeout=10)
        with subprocess.Popen(command, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as process:
            self.interruptible_process = process
            try:
                stdout, stderr = process.communicate(timeout=10)
            finally:
                self.interruptible_process = None
                if process.poll() is None:
                    process.kill()
            return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)


def load_tests(loader, _tests, _pattern):
    # The remaining original cases drive host workers, workflow shell, or other
    # executables, not scripts/nuc_shipping.py. The oracle suite still runs them.
    cli_cases = (
        "test_retired_domain_reload_refuses_before_receipt_or_dispatch",
        "test_request_before_ci_and_concurrent_replay_submit_once",
        "test_pilot_checks_are_opt_in_and_cannot_change_on_replay",
        "test_pilot_recovery_requires_checks_and_cannot_change_on_replay",
        "test_ha_monitor_setup_is_opt_in_and_cannot_change_on_replay",
        "test_full_deploy_allows_ha_restart_by_default",
        "test_explicit_ha_continuity_cannot_be_dropped_on_replay",
        "test_no_deploy_is_offline_and_cannot_be_rearmed_by_replay",
        "test_missing_authority_push_only_and_moved_main_reject_requests",
        "test_uncertain_dispatch_reconciles_raced_run_without_retry",
        "test_auth_failure_can_retry_but_process_death_preserves_dispatch_claim",
    )
    return unittest.TestSuite(BloodShippingOracleCases(case) for case in cli_cases)
