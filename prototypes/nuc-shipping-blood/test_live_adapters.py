"""Unswitched shipping adapter exercised only against a loopback HTTP server."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from test_fixture_driver import FIXTURE_BINARY, RECEIPT, SHA


class ShippingHttpTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir=Path(__file__).parent / "build")
        self.addCleanup(directory.cleanup)
        self.receipt = Path(directory.name) / "receipt.json"
        self.receipt.write_text(json.dumps(RECEIPT))
        self.trace = []
        self.status = 200
        self.drop = False
        self.dispatch_status = 204
        self.pages = []
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def send_json(self, status, body):
                self.send_response(status)
                self.end_headers()
                self.wfile.write(json.dumps(body).encode())

            def do_GET(self):
                owner.trace.append(("GET", self.path))
                if self.path == "/user":
                    self.send_json(owner.status, {"login": "fixture", "message": "fixture-token-must-not-leak"})
                elif self.path.endswith("/main"):
                    self.send_json(200, {"object": {"sha": SHA}})
                else:
                    self.send_json(200, {"workflow_runs": owner.pages})

            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                owner.trace.append(("POST", payload, json.loads(owner.receipt.read_text())["nucShipping"]["state"]))
                if owner.drop:
                    self.close_connection = True
                    return
                self.send_response(owner.dispatch_status)
                self.end_headers()

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.env = os.environ | {"NUC_TEST_GITHUB_API": f"http://127.0.0.1:{server.server_port}", "GH_TOKEN": "fixture-token-must-not-leak", "PATH": "/nonexistent"}

    def run_cli(self, *args, env=None):
        return subprocess.run([FIXTURE_BINARY, "shipping", "--receipt", self.receipt, *args],
                              env=self.env if env is None else env, text=True, capture_output=True, timeout=10)

    def request(self):
        return self.run_cli("request", "--sha", SHA, "--thread", "fixture", "--deployment-authority", "approved test")

    def test_concurrent_deliveries_send_once_after_durable_claim(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.request(), range(2)))
        self.assertEqual([r.returncode for r in results], [0, 0], [r.stderr for r in results])
        self.assertEqual([entry for entry in self.trace if entry[0] == "POST"], [
            ("POST", {"ref": "main", "inputs": {"expected_sha": SHA, "preserve_ha": "false"}}, "dispatch_unknown")])

    def test_lost_response_is_reconciled_but_never_resent(self):
        self.drop = True
        first = self.request()
        self.assertEqual(first.returncode, 1)
        self.assertIn("Dispatch outcome unknown", first.stderr)
        claim = json.loads(self.receipt.read_text())["nucShipping"]
        self.pages = [{"id": 91, "event": "workflow_dispatch", "display_title": f"Deploy NUC {SHA}",
                       "actor": {"login": "fixture"}, "created_at": claim["dispatchStartedAt"], "html_url": "https://fixture.invalid/91"}]
        result = self.request()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["deploymentRunId"], 91)
        self.assertEqual(sum(entry[0] == "POST" for entry in self.trace), 1)

    def test_crash_between_claim_and_send_never_posts_on_restart(self):
        result = self.run_cli("request", "--sha", SHA, "--thread", "fixture", "--deployment-authority", "approved test",
                              env=self.env | {"NUC_TEST_INTERRUPT_CLAIM": "1"})
        self.assertEqual(result.returncode, 72)
        self.assertEqual(json.loads(self.receipt.read_text())["nucShipping"]["state"], "dispatch_unknown")
        self.assertEqual(self.request().returncode, 0)
        self.assertFalse(any(entry[0] == "POST" for entry in self.trace))

    def test_expired_token_is_sanitized_and_leaves_preflight_retryable(self):
        self.status = 401
        first = self.request()
        self.assertEqual(first.returncode, 1)
        self.assertIn("HTTP 401", first.stderr)
        self.assertNotIn("fixture-token-must-not-leak", first.stderr)
        self.assertEqual(json.loads(self.receipt.read_text())["nucShipping"]["state"], "request_pending")
        self.assertFalse(any(entry[0] == "POST" for entry in self.trace))
        self.status = 200
        self.assertEqual(self.request().returncode, 0)

    def test_unexpected_success_status_keeps_dispatch_uncertain(self):
        self.dispatch_status = 202
        first = self.request()
        self.assertEqual(first.returncode, 1, first.stderr)
        self.assertIn("Dispatch outcome unknown", first.stderr)
        self.assertEqual(json.loads(self.receipt.read_text())["nucShipping"]["state"], "dispatch_unknown")
        self.assertEqual(self.request().returncode, 0)
        self.assertEqual(sum(row[0] == "POST" for row in self.trace), 1)

    def test_token_with_newline_is_rejected_without_emitting_a_request(self):
        result = self.run_cli("request", "--sha", SHA, "--thread", "fixture", "--deployment-authority", "approved test",
                              env=self.env | {"GH_TOKEN": "line-injection-marker\nheader = bad"})
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("Invalid curl configuration value", result.stderr)
        self.assertNotIn("line-injection-marker", result.stderr)
        self.assertEqual(self.trace, [])
