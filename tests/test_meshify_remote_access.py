import hashlib
import http.client
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import tempfile
import threading
import types
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

OMARCHY = Path(__file__).resolve().parents[1] / "hosts/meshify/omarchy"


class RemoteAccessTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)

    def run_script(self, script, action):
        return subprocess.run(
            [str(OMARCHY / script), action],
            env={
                **os.environ,
                "HOME": str(self.home),
                "PATH": f"{self.home}/bin:{os.environ['PATH']}",
            },
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )

    def test_steam_layout_preserves_other_controls_and_original_bytes(self):
        layout = self.home / ".local/share/Steam/controller_base/desktop_neptune.vdf"
        layout.parent.mkdir(parents=True)
        binding = b'\t\t"binding" "controller_action SHOW_KEYBOARD"\r\n'
        original = (
            b'"layout"\r\n{\r\n"button_x"\r\n{\r\n'
            + binding
            + b'\t\t"binding" "gamepad x"\r\n}\r\n'
            + b'"button_y"\r\n{\r\n'
            + binding
            + b"}\r\n"
            + b'"button_x_chord"\r\n{\r\n'
            + binding
            + b"}\r\n}\r\n"
        )
        layout.write_bytes(original)
        script = "local/bin/meshify-steam-layout"
        self.assertNotEqual(self.run_script(script, "check").returncode, 0)
        self.assertEqual(layout.read_bytes(), original)
        for action in ("restore", "restore", "check"):
            result = self.run_script(script, action)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(layout.read_bytes(), original.replace(binding, b"", 1))
        backup = self.home / ".local/state/meshify-steam/desktop_neptune.vdf.original"
        self.assertEqual(backup.read_bytes(), original)

    def test_restore_retires_vnc_and_check_detects_installation_drift(self):
        # Supply an installed receipt so this drill cannot download or build.
        installer = OMARCHY / "setup-remote-access"
        patch = OMARCHY / "patches/tailremote-mobile-text.patch"
        binary = self.home / ".local/bin/tailremote"
        binary.parent.mkdir(parents=True)
        binary.write_text("#!/bin/sh\nexit 0\n")
        binary.chmod(0o755)
        asset = self.home / ".local/share/tailremote/web/app.js"
        asset.parent.mkdir(parents=True)
        asset.write_text("preserved asset\n")
        receipt = self.home / ".local/state/tailremote/installation.sha256"
        receipt.parent.mkdir(parents=True)
        receipt.write_text(
            hashlib.sha256(installer.read_bytes() + patch.read_bytes()).hexdigest()
            + "\n"
            + "".join(
                f"{hashlib.sha256(path.read_bytes()).hexdigest()}  "
                f"{path.relative_to(self.home)}\n"
                for path in (binary, asset)
            )
        )
        retired = [
            ".config/systemd/user/meshify-phone-lock.service",
            ".local/bin/meshify-phone-lock",
            ".local/state/meshify-remote-access/meshify-phone-lock.before",
            ".local/opt/meshify-lock/bin/wayvnc",
        ]
        for relative in retired:
            path = self.home / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("retired\n")
        link = (
            self.home
            / ".config/systemd/user/graphical-session.target.wants/meshify-phone-lock.service"
        )
        link.parent.mkdir(parents=True)
        link.symlink_to("../meshify-phone-lock.service")
        wake = self.home / ".local/bin/meshify-remote-wake"
        wake.write_text("keep the shared helper\n")
        systemctl = self.home / "bin/systemctl"
        systemctl.parent.mkdir()
        systemctl.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$HOME/services.log"\n')
        systemctl.chmod(0o755)
        self.assertNotEqual(
            self.run_script("setup-remote-access", "check").returncode, 0
        )
        for action in ("restore", "restore", "check"):
            result = self.run_script("setup-remote-access", action)
            self.assertEqual(result.returncode, 0, result.stderr)
        for relative in retired:
            self.assertFalse((self.home / relative).exists())
        self.assertFalse(link.is_symlink())
        self.assertFalse((self.home / ".local/opt/meshify-lock").exists())
        self.assertEqual(wake.read_text(), "keep the shared helper\n")
        self.assertIn(
            "--user disable --now meshify-phone-lock.service",
            (self.home / "services.log").read_text(),
        )
        asset.write_text("changed by upstream\n")
        result = self.run_script("setup-remote-access", "check")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("differs from the pinned build", result.stderr)
        self.assertEqual(asset.read_text(), "changed by upstream\n")


class AccessGateTest(unittest.TestCase):
    def test_only_one_owner_identity_can_forward_requests(self):
        loader = importlib.machinery.SourceFileLoader(
            "meshify_tailremote_access",
            str(OMARCHY / "local/bin/meshify-tailremote-access"),
        )
        gate = importlib.util.module_from_spec(
            importlib.util.spec_from_loader(loader.name, loader)
        )
        loader.exec_module(gate)
        requests = []

        class Upstream(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                requests.append((self.path, body, self.headers["Content-Type"]))
                self.send_response(201)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"accepted":true}')

            def log_message(self, *args):
                pass

        def serve(handler):
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            self.addCleanup(server.server_close)
            self.addCleanup(thread.join)
            self.addCleanup(server.shutdown)
            return server

        upstream = serve(Upstream)
        # Replace only the backend address, leaving both HTTP servers real.
        gate.http = types.SimpleNamespace(
            client=types.SimpleNamespace(
                HTTPConnection=lambda host, port, timeout: http.client.HTTPConnection(
                    host, upstream.server_port, timeout=timeout
                ),
                HTTPException=http.client.HTTPException,
            )
        )
        proxy = serve(gate.AccessProxy)
        owner = ("Tailscale-User-Login", "edmundmiller@github")
        for headers, status in [
            ([], 403),
            ([(owner[0], "someone-else@github")], 403),
            ([owner, owner], 403),
            ([owner, (owner[0], "someone-else@github")], 403),
            ([(owner[0], "edmundmiller@github, someone-else@github")], 403),
            ([owner], 201),
        ]:
            with self.subTest(headers=headers):
                connection = http.client.HTTPConnection(
                    "127.0.0.1", proxy.server_port, timeout=5
                )
                self.addCleanup(connection.close)
                payload = b'{"display":"DP-1","offer":"example"}'
                connection.putrequest("POST", "/offer?display=DP-1")
                for name, value in headers:
                    connection.putheader(name, value)
                connection.putheader("Content-Type", "application/json")
                connection.putheader("Content-Length", str(len(payload)))
                connection.endheaders(payload)
                response = connection.getresponse()
                self.assertEqual(response.status, status)
                body = response.read()
                if status == 201:
                    self.assertEqual(json.loads(body), {"accepted": True})
        self.assertEqual(
            requests,
            [
                (
                    "/offer?display=DP-1",
                    b'{"display":"DP-1","offer":"example"}',
                    "application/json",
                )
            ],
        )


if __name__ == "__main__":
    unittest.main()
