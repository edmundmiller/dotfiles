import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
UPDATER = ROOT / "overlays/pi/update.py"


class PiUpdateTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.directory = self.root / "overlays/pi"
        self.directory.mkdir(parents=True)
        self.flake = self.root / "flake.nix"
        self.lock = self.root / "flake.lock"
        self.harness = self.directory / "package-harness.json"
        self.flake.write_text('''{
  inputs = {
    pi.url = "github:earendil-works/pi/stable";
    other.url = "github:example/other/v7";
  };
}
''')
        self.lock.write_text('{"old":true}\n')
        self.harness.write_text('{"ref":"v1.4.0","patches":[],"checks":[["npm","run","build:offline"]]}\n')
        self.original = self.source_bytes()
        self.log = self.root / "nix-arguments"
        tools = self.root / "bin"
        tools.mkdir()
        nix = tools / "nix"
        nix.write_text('''#!/bin/sh
set -eu
printf '%s\\n' "$@" > "$PI_TEST_LOG"
printf '{"updated":true}\\n' > "$PI_TEST_ROOT/flake.lock"
exit "${PI_TEST_EXIT:-0}"
''')
        nix.chmod(0o755)
        self.env = os.environ | {
            "PATH": str(tools),
            "PI_TEST_ROOT": str(self.root),
            "PI_TEST_LOG": str(self.log),
        }

    def source_bytes(self):
        return tuple(path.read_bytes() for path in (self.flake, self.lock, self.harness))

    def run_update(self, version):
        return subprocess.run(
            [sys.executable, str(UPDATER), str(self.directory), version],
            env=self.env, capture_output=True, text=True, timeout=10,
        )

    def test_updates_upstream_input_lock_and_harness_together(self):
        result = self.run_update("1.5.0")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('pi.url = "github:earendil-works/pi/v1.5.0";', self.flake.read_text())
        self.assertIn('other.url = "github:example/other/v7";', self.flake.read_text())
        self.assertEqual(json.loads(self.lock.read_text()), {"updated": True})
        self.assertEqual(json.loads(self.harness.read_text()), {
            "ref": "v1.5.0", "patches": [], "checks": [["npm", "run", "build:offline"]],
        })
        self.assertEqual(self.log.read_text().splitlines(), ["flake", "lock", str(self.root)])

    def test_failed_lock_restores_all_source_even_after_partial_write(self):
        self.env["PI_TEST_EXIT"] = "9"
        result = self.run_update("1.5.0")
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(self.log.exists(), "must exercise a real child failure")
        self.assertEqual(self.source_bytes(), self.original)

    def test_same_version_preserves_pins_without_running_nix(self):
        result = self.run_update("1.4.0")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.log.exists())
        self.assertEqual(self.source_bytes(), self.original)

    def test_rejects_downgrades_and_non_release_versions_without_writing(self):
        for version in ("1.3.9", "latest", "1.5.0; touch unsafe", "1.5.0-beta.1"):
            with self.subTest(version=version):
                result = self.run_update(version)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertFalse(self.log.exists())
                self.assertEqual(self.source_bytes(), self.original)

    def test_missing_input_is_rejected_without_writing(self):
        self.flake.write_text('{}\n')
        original = self.source_bytes()
        result = self.run_update("1.5.0")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("expected exactly one upstream Pi input", result.stderr)
        self.assertFalse(self.log.exists())
        self.assertEqual(self.source_bytes(), original)
