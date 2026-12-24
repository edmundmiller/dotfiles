"""Exercise pinned curl arguments and production override refusal without remote calls."""
import json
import os
from pathlib import Path
import shutil
import ssl
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from test_fixture_driver import RECEIPT, SHA


class PackagedTransportTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.receipt = self.root / "receipt.json"
        self.receipt.write_text(json.dumps(RECEIPT))

    def request(self, binary, *extra, **env):
        return subprocess.run(
            [binary, "shipping", "--receipt", self.receipt, "request", "--sha", SHA, "--thread", "fixture",
             "--deployment-authority", "approved test", *extra],
            env={"PATH": "/nonexistent", "GH_TOKEN": "fixture-token", **env},
            text=True, capture_output=True, timeout=10,
        )

    @unittest.skipUnless(os.getenv("NUC_PRODUCTION_BINARY"), "packaged production runtime not supplied")
    def test_production_refuses_overrides_but_can_record_a_skip_without_python(self):
        binary = os.environ["NUC_PRODUCTION_BINARY"]
        result = self.request(binary, "--no-deploy", NUC_TEST_GITHUB_API="http://127.0.0.1:1")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("Test HTTP override is unavailable", result.stderr)
        self.assertNotIn("nucShipping", json.loads(self.receipt.read_text()))
        result = self.request(binary, "--no-deploy")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["state"], "skipped")

    @unittest.skipUnless(os.getenv("NUC_PINNED_LOOPBACK_BINARY"), "packaged curl loopback build not supplied")
    def test_pinned_curl_rejects_an_untrusted_certificate_before_request(self):
        openssl = shutil.which("openssl")
        if not openssl:
            self.skipTest("openssl is required for a disposable HTTPS server")
        key = self.root / "tls.key"
        cert = self.root / "tls.pem"
        subprocess.run([openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-subj",
                        "/CN=127.0.0.1", "-addext", "subjectAltName=IP:127.0.0.1", "-keyout", key, "-out", cert],
                       check=True, capture_output=True, timeout=10)
        received = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                received.append(self.path)
                self.send_error(401)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        server.socket = context.wrap_socket(server.socket, server_side=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        result = self.request(os.environ["NUC_PINNED_LOOPBACK_BINARY"],
                              NUC_TEST_GITHUB_API=f"https://127.0.0.1:{server.server_port}")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("certificate verification failed before send", result.stderr)
        self.assertNotIn("fixture-token", result.stderr)
        self.assertEqual(received, [])
