"""Run the unit's real start and stop commands against an isolated Tailscale LocalAPI."""

import copy
import http.server
import json
import shlex
import socketserver
import subprocess
import sys
import tempfile
import threading
from pathlib import Path


node_routes = {"8090": {"TCPForward": "127.0.0.1:8090"}}
state = {
    "TCP": copy.deepcopy(node_routes),
    "Services": {
        "svc:homepage": {"TCP": {"443": {"HTTPS": True}}},
        "svc:sonarr": {"TCP": {"443": {"HTTPS": True}}},
    },
}
prefs = {"AdvertiseServices": ["svc:homepage", "svc:sonarr"]}


class LocalAPIHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def do_GET(self):
        if self.path.startswith("/localapi/v0/status"):
            value = {
                "BackendState": "Running",
                "Self": {"DNSName": "nuc.example.ts.net.", "Tags": ["tag:server"], "CapMap": {"https": []}},
                "CurrentTailnet": {"MagicDNSSuffix": "example.ts.net"},
            }
        elif self.path == "/localapi/v0/serve-config":
            value = state
        elif self.path == "/localapi/v0/prefs":
            value = prefs
        else:
            self.send_error(404)
            return
        self.respond(value)

    def do_PATCH(self):
        if self.path != "/localapi/v0/prefs":
            self.send_error(404)
            return
        update = self.read_json()
        if update.get("AdvertiseServicesSet"):
            prefs["AdvertiseServices"] = update.get("AdvertiseServices")
        self.respond(prefs)

    def do_POST(self):
        if self.path != "/localapi/v0/serve-config":
            self.send_error(404)
            return
        update = self.read_json()
        state.clear()
        state.update(update or {})
        self.respond({})

    def read_json(self):
        if self.headers.get("Transfer-Encoding") == "chunked":
            body = bytearray()
            while size := int(self.rfile.readline(), 16):
                body.extend(self.rfile.read(size))
                assert self.rfile.read(2) == b"\r\n"
            assert self.rfile.readline() == b"\r\n"
            return json.loads(body)
        return json.loads(self.rfile.read(int(self.headers["Content-Length"])))

    def respond(self, value):
        body = json.dumps(value).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run(command):
    cli, *args = shlex.split(command)
    subprocess.run([cli, f"--socket={socket_path}", *args], check=True, timeout=15)


stop, routes, *starts = sys.argv[1:]
with tempfile.TemporaryDirectory() as directory:
    socket_path = str(Path(directory) / "tailscaled.sock")
    with socketserver.UnixStreamServer(socket_path, LocalAPIHandler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            for command in starts:
                run(command)
            for name, target in json.loads(routes).items():
                service = state["Services"][f"svc:{name}"]
                assert service["TCP"]["443"].get("HTTPS"), name
                web = service["Web"][f"{name}.example.ts.net:443"]
                assert web["Handlers"]["/"]["Proxy"] == target, name
                assert f"svc:{name}" in prefs["AdvertiseServices"]
            run(stop)
        finally:
            server.shutdown()
            thread.join()

assert not state.get("Services"), state
assert not prefs.get("AdvertiseServices"), prefs
assert state.get("TCP") == node_routes, "Cleanup removed node-level forwarding"
