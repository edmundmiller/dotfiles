import copy
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SYNC = ROOT / "config/hex/sync-words.py"
# CONTROL_VERSION of the packaged Hex (packages/hex); bump with the package.
HEX_CONTROL_VERSION = 6


class HexWordsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)
        self.mode = {
            "name": "Global",
            "transformations": ["fixture-transform"],
            "post_processing": {"enabled": False, "prompt": "Keep this local prompt"},
            "replacements": [
                {"matched_phrase": "PROJECT  NAME", "output": "Old spelling"},
                {"matched_phrase": "local phrase", "output": "Local output"},
            ],
        }
        self.vocabulary = {"LocalTerm": ["local term"]}
        self.failure = False
        state = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if (
                    self.path != "/control"
                    or self.headers["Authorization"] != "Bearer fixture-token"
                ):
                    self.send_error(403)
                    return
                if request.get("version") != HEX_CONTROL_VERSION:
                    # Hex 3.7.0 answers any other version this way (docs/cli.md).
                    reply = {
                        "status": "error",
                        "code": "version-mismatch",
                        "message": "private reply must not be logged",
                    }
                elif state.failure:
                    reply = {
                        "status": "error",
                        "message": "private reply must not be logged",
                    }
                elif request["command"] == "settings-get":
                    reply = {
                        "status": "settings",
                        "settings": [{"key": request["key"], "value": state.mode}],
                    }
                elif request["command"] == "settings-set":
                    state.mode = json.loads(request["value"])
                    reply = {"status": "done", "changed": True}
                elif request["command"] == "vocabulary-add":
                    spellings = state.vocabulary.setdefault(request["term"], [])
                    spellings.extend(s for s in request["sounds_like"] if s not in spellings)
                    reply = {"status": "done", "changed": True}
                else:
                    self.send_error(400)
                    return
                body = json.dumps({"version": HEX_CONTROL_VERSION, **reply}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        worker = threading.Thread(target=self.server.serve_forever)
        worker.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(worker.join)
        self.addCleanup(self.server.shutdown)
        (self.home / "local-api.json").write_text(
            json.dumps(
                {
                    "port": self.server.server_port,
                    "token": "fixture-token",
                    "apiVersion": "2",
                }
            )
        )
        # Model age's process boundary, not its cryptography. A real-age round trip
        # can use the same CLI by setting HEX_WORDS_TEST_AGE to an installed age.
        self.age = self.home / "age"
        self.age.write_text(
            "#!/usr/bin/env python3\nimport pathlib, sys\nsys.stdout.buffer.write(pathlib.Path(sys.argv[-1]).read_bytes())\n"
        )
        self.age.chmod(0o755)
        self.recipient = None
        if binary := os.environ.get("HEX_WORDS_TEST_AGE"):
            self.age = Path(binary)
            identity = self.home / ".ssh/id_ed25519"
            identity.parent.mkdir()
            keygen = self.age.with_name("age-keygen")
            subprocess.run([keygen, "-o", identity], check=True, capture_output=True)
            self.recipient = subprocess.check_output([keygen, "-y", identity], text=True).strip()

    def source(self, name, value):
        path = self.home / name
        text = value if isinstance(value, str) else json.dumps(value)
        if self.recipient:
            encrypted = subprocess.run(
                [self.age, "--encrypt", "--recipient", self.recipient],
                input=text.encode(),
                capture_output=True,
                check=True,
            )
            path.write_bytes(encrypted.stdout)
        else:
            path.write_text(text)
        return path

    def run_sync(self, *sources):
        return subprocess.run(
            [
                sys.executable,
                SYNC,
                "--age",
                self.age,
                "--data-dir",
                self.home,
                *sources,
            ],
            check=False,
            capture_output=True,
            text=True,
            env={**os.environ, "HOME": str(self.home)},
        )

    def test_merges_legacy_and_phone_words_preserving_global_and_local_entries(self):
        legacy = self.source(
            "legacy.age", "# A comment\nBuildKit | build kit, build cat\nPlainTerm\n"
        )
        phone = self.source(
            "phone.age",
            {
                "format": "hex.words",
                "version": 1,
                "vocabulary": [{"term": "PhoneTerm", "soundsLike": ["phone term"]}],
                "replacements": [
                    {"heard": "Project name", "write": "New spelling"},
                    {"heard": "delete this", "write": ""},
                    {
                        "heard": "insert this",
                        "write": "  first\nsecond\t",
                        "learned": True,
                    },
                ],
            },
        )
        expected = copy.deepcopy(self.mode)
        expected["replacements"] = [
            {"matched_phrase": "Project name", "output": "New spelling"},
            {"matched_phrase": "local phrase", "output": "Local output"},
            {"matched_phrase": "delete this", "output": ""},
            {"matched_phrase": "insert this", "output": "  first\nsecond\t"},
        ]
        for _ in range(2):
            result = self.run_sync(legacy, phone)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(self.mode, expected)
            self.assertEqual(
                self.vocabulary,
                {
                    "LocalTerm": ["local term"],
                    "BuildKit": ["build kit", "build cat"],
                    "PlainTerm": [],
                    "PhoneTerm": ["phone term"],
                },
            )
            self.assertNotIn("New spelling", result.stdout + result.stderr)
            self.assertNotIn("PhoneTerm", result.stdout + result.stderr)

    def test_bad_later_file_causes_no_hex_changes(self):
        good = self.source("legacy.age", "MustNotBeAdded\n")
        bad_values = [
            [],
            {"format": "other", "version": 1},
            {"format": "hex.words", "version": True},
            {"format": "hex.words", "version": 2},
            {
                "format": "hex.words",
                "version": 1,
                "replacements": [{"heard": "bad", "write": None}],
            },
            {
                "format": "hex.words",
                "version": 1,
                "vocabulary": [{"term": "bad", "soundsLike": "not a list"}],
            },
        ]
        original = copy.deepcopy(self.mode)
        for value in bad_values:
            with self.subTest(value=value):
                bad = self.source("invalid.age", value)
                result = self.run_sync(good, bad)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(self.mode, original)
                self.assertEqual(self.vocabulary, {"LocalTerm": ["local term"]})

    def test_missing_ciphertext_is_not_a_successful_sync(self):
        result = self.run_sync(self.home / "missing.age")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("Traceback", result.stderr)
        self.assertIn("sync failed", result.stderr)

    def test_hex_refusal_does_not_leak_private_response(self):
        self.failure = True
        result = self.run_sync(self.source("legacy.age", "PrivateTerm\n"))
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("private reply", result.stdout + result.stderr)
        self.assertNotIn("PrivateTerm", result.stdout + result.stderr)

    def test_version_mismatch_names_the_cause(self):
        global HEX_CONTROL_VERSION
        HEX_CONTROL_VERSION, saved = HEX_CONTROL_VERSION + 1, HEX_CONTROL_VERSION
        self.addCleanup(globals().__setitem__, "HEX_CONTROL_VERSION", saved)
        result = self.run_sync(self.source("legacy.age", "PrivateTerm\n"))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("control version", result.stderr)
        self.assertNotIn("private reply", result.stdout + result.stderr)
        self.assertEqual(self.vocabulary, {"LocalTerm": ["local term"]})

    def test_meshify_wrapper_selects_only_personal_sources(self):
        dotfiles = self.home / ".config/dotfiles"
        (dotfiles / "config/hex").mkdir(parents=True)
        (dotfiles / "config/hex/sync-words.py").write_text(
            "import json, sys\nprint(json.dumps(sys.argv[1:]))\n"
        )
        result = subprocess.run(
            ["bash", ROOT / "hosts/meshify/omarchy/local/bin/hex-sync-words"],
            env={**os.environ, "HOME": str(self.home)},
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(
            json.loads(result.stdout),
            [
                "--identity",
                str(self.home / ".ssh/hex_words_ed25519"),
            ]
            + [
                str(dotfiles / "hosts/shared/secrets" / name)
                for name in ("hex-vocabulary-personal.age", "hex-words-personal.age")
            ],
        )


if __name__ == "__main__":
    unittest.main()
