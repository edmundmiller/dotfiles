import copy
import importlib.util
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SYNC = ROOT / "config/hex/sync-words.py"
_SPEC = importlib.util.spec_from_file_location("sync_words", SYNC)
SYNC_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(SYNC_MODULE)


def blood_fixtures(test):
    # The Nix renderer's output on tests/hex_blood_fixtures.nix. The flake
    # check passes a prebuilt copy; locally, evaluate it with nix.
    if path := os.environ.get("HEX_BLOOD_FIXTURES"):
        return json.loads(Path(path).read_text())
    if not shutil.which("nix"):
        test.skipTest("requires nix or HEX_BLOOD_FIXTURES")
    return json.loads(
        subprocess.check_output(
            ["nix", "eval", "--json", "--file", ROOT / "tests/hex_blood_fixtures.nix"],
            stderr=subprocess.DEVNULL,
        )
    )


# CONTROL_VERSION of Meshify’s Hex.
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
                    # Classic Hex answers any other version this way (docs/cli.md).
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

    @unittest.skipUnless(os.environ.get("BLOOD_HEX_BIN"), "requires the pinned Blood release")
    def test_blood_activation(self):
        binary = os.environ["BLOOD_HEX_BIN"]
        phone = self.source(
            "phone.age",
            {
                "format": "hex.words",
                "version": 1,
                "vocabulary": [{"term": "BuildKit", "soundsLike": ["build cat"]}],
                "replacements": [{"heard": "Project name", "write": "New; spelling"}],
            },
        )
        legacy = self.source("legacy.age", "BuildKit | build kit")
        root = self.home / ".blood-hex"
        meeting = self.home / "Library/Application Support/hex/meetings/1765731600000"
        meeting.mkdir(parents=True)
        (meeting / "manifest.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "id": meeting.name,
                    "title": "Review",
                    "status": "complete",
                    "created_at_ms": int(meeting.name),
                }
            )
        )
        rows = blood_fixtures(self)["roundTrip"]["rows"]
        manifest = self.home / "manifest.json"
        args = ["--blood", binary, "--manifest", manifest]
        manifest.write_text(json.dumps({"settings": rows}))
        first = self.run_sync(*args)
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertFalse((root / "meetings").exists())
        imported = self.run_sync("--blood", binary, "--import-meetings")
        self.assertEqual(imported.returncode, 0, imported.stderr)
        self.assertTrue((root / "meetings" / meeting.name / "manifest.json").is_file())
        manifest.write_text(
            json.dumps(
                {
                    "settings": rows,
                    "vocabulary": [
                        {"term": "buildkit", "soundsLike": ["public spelling"]},
                        {"term": "Pi Roam", "soundsLike": ["pyroam"]},
                    ],
                    "secrets": [str(legacy), str(phone)],
                }
            )
        )
        with sqlite3.connect(root / "history.sqlite") as db:
            self.assertEqual(dict(db.execute("SELECT * FROM settings"))["history_retention"], "7d")
            db.executemany(
                "INSERT OR REPLACE INTO settings VALUES (?,?)",
                [
                    ("history_retention", "forever"),
                    ("model_path", "local.gguf"),
                    ("replacements", r"local=>keep\; me;PROJECT  NAME=>Old"),
                ],
            )
            db.commit()
            for _ in range(2):
                result = self.run_sync(*args)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn("BuildKit", result.stdout + result.stderr)
                values = dict(db.execute("SELECT * FROM settings"))
                self.assertEqual(values["history_retention"], "7d")
                self.assertEqual(values["model_path"], "local.gguf")
                self.assertEqual(values["save_audio"], "1")
                self.assertEqual(values["dictation_modes"], rows["dictation_modes"])
                self.assertIn("model_path", result.stderr)
                self.assertEqual(
                    json.loads(values["vocab_v2_hexwords"])["terms"],
                    [
                        {"term": "BuildKit", "soundsLike": ["build kit", "build cat"]},
                        {"term": "Pi Roam", "soundsLike": ["pyroam"]},
                    ],
                )
                self.assertCountEqual(
                    values["replacements"].splitlines(),
                    [
                        r"local=>keep\; me",
                        r"Project name=>New\; spelling",
                        "buildkit=>BuildKit",
                        "build kit=>BuildKit",
                        "build cat=>BuildKit",
                        "pi roam=>Pi Roam",
                        "pyroam=>Pi Roam",
                    ],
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

    def test_private_spellings_win_over_public_duplicates(self):
        vocabulary = [{"term": "BuildKit", "soundsLike": ["build kit"]}]
        SYNC_MODULE.add_missing(
            vocabulary,
            [
                {"term": "buildkit", "soundsLike": ["public spelling"]},
                {"term": "Pi Roam", "soundsLike": ["pyroam"]},
                {"term": "PI  ROAM", "soundsLike": []},
            ],
        )
        self.assertEqual(
            vocabulary,
            [
                {"term": "BuildKit", "soundsLike": ["build kit"]},
                {"term": "Pi Roam", "soundsLike": ["pyroam"]},
            ],
        )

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

    def test_host_directories_supplement_private_terms(self):
        hosts = self.home / "hosts"
        hosts.mkdir()
        for name in ("new-host", "seqeratop", "shared", "spares", ".cache", "_helpers"):
            (hosts / name).mkdir()
        (hosts / "home-network.json").touch()
        source = self.source("personal.age", "New-Host | new host")
        result = self.run_sync("--hosts-dir", hosts, source)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.vocabulary,
            {"LocalTerm": ["local term"], "New-Host": ["new host"], "seqeratop": []},
        )

    def test_blood_export_round_trips_nix_rendered_modes(self):
        fixture = blood_fixtures(self)["roundTrip"]
        declared, values = fixture["declared"], fixture["rows"]
        self.assertEqual(values["save_audio"], "1")
        self.assertEqual(SYNC_MODULE.parse_modes(values["dictation_modes"]), declared)
        database = self.home / "history.sqlite"
        with sqlite3.connect(database) as db:
            db.execute("CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            db.executemany(
                "INSERT INTO settings VALUES (?,?)",
                [*values.items(), ("vocab_v2_hexwords", "PrivateTerm"), ("replacements", "a=>b")],
            )
        result = subprocess.run(
            [sys.executable, SYNC, "--export", database], capture_output=True, text=True, check=True
        )
        self.assertNotIn("PrivateTerm", result.stdout)
        self.assertEqual(
            json.loads(result.stdout),
            {"settings": {"history_retention": "7d", "save_audio": "1"}, "modes": declared},
        )

    def test_nix_rejects_unsafe_profiles(self):
        unsafe = blood_fixtures(self)["unsafe"]
        self.assertEqual(len(unsafe), 6)
        for errors in unsafe:
            self.assertTrue(errors)

    def test_real_profiles_are_valid(self):
        for name, fixture in blood_fixtures(self)["profiles"].items():
            with self.subTest(name):
                self.assertEqual(fixture["errors"], [])

    def test_nix_and_python_render_identical_rows(self):
        # Nix renders the Macs' rows, Python renders Meshify's; they must agree.
        fixtures = blood_fixtures(self)
        cases = {"roundTrip": fixtures["roundTrip"], **fixtures["profiles"]}
        self.assertEqual(set(cases), {"roundTrip", "mac", "meshify"})
        for name, fixture in cases.items():
            with self.subTest(name):
                self.assertEqual(SYNC_MODULE.blood_settings(fixture["profile"]), fixture["rows"])

    def test_python_rejects_unsafe_profiles(self):
        modes = [{"id": "global", "name": "Global", "global": True}]
        for config in (
            {"settings": {}, "modes": modes},
            {"settings": {"history_retention": "7d", "replacements": "a=>b"}, "modes": modes},
            {"settings": {"history_retention": "7d"}, "modes": []},
            {"settings": {"history_retention": "7d"}, "modes": modes * 2},
            {"settings": {"history_retention": "7d"}, "modes": [{**modes[0], "style": "loud"}]},
            {"settings": {"history_retention": "7d"}, "modes": [{**modes[0], "colour": "red"}]},
        ):
            with self.assertRaises(ValueError):
                SYNC_MODULE.blood_settings(config)

    def test_manifest_rejects_unsafe_rows(self):
        manifest = self.home / "manifest.json"
        for rows in (
            {},
            {"history_retention": ""},
            {"history_retention": "7d", "replacements": "a=>b"},
            {"history_retention": "7d", "save_audio": True},
        ):
            manifest.write_text(json.dumps({"settings": rows}))
            with self.assertRaises((ValueError, TypeError)):
                SYNC_MODULE.read_manifest(manifest)

    def test_meshify_profile_is_valid(self):
        path = ROOT / "hosts/meshify/omarchy/config/blood-hex/settings.json"
        values = SYNC_MODULE.blood_settings(json.loads(path.read_text()))
        # Pods keeps AirPods on A2DP; Blood must not avoid Bluetooth microphones.
        self.assertEqual(values["avoid_bt_hfp"], "0")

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
                "--hosts-dir",
                str(dotfiles / "hosts"),
            ]
            + [
                str(dotfiles / "hosts/shared/secrets" / name)
                for name in ("hex-vocabulary-personal.age", "hex-words-personal.age")
            ],
        )


if __name__ == "__main__":
    unittest.main()
