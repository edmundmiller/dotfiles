#!/usr/bin/env python3
"""Compare opt-in Blood wrappers with the Python oracle on disposable local repos."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LIST_WRAPPER = os.environ["BLOOD_PKG_LIST"]
CHECK_WRAPPER = os.environ["BLOOD_PKG_CHECK"]
PYTHON_HARNESS = os.environ["PYTHON_HARNESS"]


def invoke(command: list[str], cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PWD": str(cwd)}
    return subprocess.run([*command, *args], cwd=cwd, env=env, text=True, capture_output=True)


def normalize(output: str) -> str:
    return re.sub(r"(?:/private)?/[^\s'\"]*/\.?pkg-check-[^/\s'\"]+/upstream", "<checkout>", output)


def git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, stdout=subprocess.DEVNULL)


class BloodWrapperParityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="package-harness-parity-")
        self.root = Path(self.temp.name)
        (self.root / "flake.nix").touch()
        (self.root / "packages" / "demo").mkdir(parents=True)
        (self.root / "overlays").mkdir()
        (self.root / "packages" / "declared").mkdir()
        (self.root / "packages" / "shared").mkdir()
        (self.root / "overlays" / "shared").mkdir()
        self.cwd = self.root / "packages" / "demo"
        self.oracle = [sys.executable, PYTHON_HARNESS]
        self.blood_list = [LIST_WRAPPER]
        self.blood_check = [CHECK_WRAPPER]

    def tearDown(self) -> None:
        self.temp.cleanup()

    def make_upstream(self) -> tuple[Path, str]:
        upstream = self.root / "upstream"
        upstream.mkdir()
        git(self.root, "init", "-q", str(upstream))
        git(upstream, "config", "user.name", "Harness Fixture")
        git(upstream, "config", "user.email", "harness-fixture@example.invalid")
        (upstream / "cli").mkdir()
        (upstream / "cli" / "value.txt").write_text("before\n")
        git(upstream, "add", "cli/value.txt")
        git(upstream, "commit", "--no-gpg-sign", "-qm", "fixture")
        ref = subprocess.run(["git", "rev-parse", "HEAD"], cwd=upstream, check=True, capture_output=True, text=True).stdout.strip()
        return upstream, ref

    def write_metadata(self, unit: str, data: dict[str, object]) -> None:
        (self.root / "packages" / unit / "package-harness.json").write_text(json.dumps(data))

    def valid_metadata(self, upstream: Path, ref: str) -> dict[str, object]:
        patches = self.root / "packages" / "demo" / "patches" / "nested"
        patches.mkdir(parents=True, exist_ok=True)
        (patches / "cli.patch").write_text(
            "diff --git a/value.txt b/value.txt\n"
            "--- a/value.txt\n+++ b/value.txt\n@@ -1 +1 @@\n-before\n+after\n"
        )
        return {
            "source": str(upstream),
            "ref": ref,
            "patches": ["patches/nested/cli.patch"],
            "checks": [[sys.executable, "-c", "from pathlib import Path; assert Path('cli/value.txt').read_text() == 'after\\n'"]],
            "directory": "cli",
        }

    def pair(self, verb: str, name: str) -> tuple[subprocess.CompletedProcess[str], subprocess.CompletedProcess[str]]:
        python = invoke(self.oracle, self.cwd, verb, name)
        blood = invoke(self.blood_check, self.cwd, name) if verb == "pkg-check" else invoke(self.blood_list, self.cwd)
        return python, blood

    def test_pkg_list_matches_exactly(self) -> None:
        python = invoke(self.oracle, self.cwd, "pkg-list")
        blood = invoke(self.blood_list, self.cwd)
        self.assertEqual((python.returncode, python.stdout, python.stderr), (blood.returncode, blood.stdout, blood.stderr))

    def test_usage_and_repository_root_errors_match(self) -> None:
        python = invoke(self.oracle, self.cwd, "pkg-list", "extra")
        blood = invoke(self.blood_list, self.cwd, "extra")
        self.assertEqual((python.returncode, python.stdout, python.stderr), (blood.returncode, blood.stdout, blood.stderr))

        python = invoke(self.oracle, self.cwd, "pkg-check")
        blood = invoke(self.blood_check, self.cwd)
        self.assertEqual((python.returncode, python.stdout, python.stderr), (blood.returncode, blood.stdout, blood.stderr))

        with tempfile.TemporaryDirectory(prefix="package-harness-no-root-") as outside:
            cwd = Path(outside)
            python = invoke(self.oracle, cwd, "pkg-list")
            blood = invoke(self.blood_list, cwd)
            self.assertEqual((python.returncode, python.stdout, python.stderr), (blood.returncode, blood.stdout, blood.stderr))

    def test_pkg_check_patch_directory_and_child_output_match(self) -> None:
        upstream, ref = self.make_upstream()
        data = self.valid_metadata(upstream, ref)
        data["checks"] = [[sys.executable, "-c", "from pathlib import Path; import sys; assert Path('cli/value.txt').read_text() == 'after\\n'; print('child-out'); print('child-err', file=sys.stderr)"]]
        self.write_metadata("demo", data)
        python, blood = self.pair("pkg-check", "demo")
        self.assertEqual(python.returncode, 0)
        self.assertEqual(blood.returncode, python.returncode)
        self.assertEqual(normalize(python.stdout), normalize(blood.stdout))
        self.assertEqual(normalize(python.stderr), normalize(blood.stderr))

    def test_nonzero_child_status_and_diagnostics_match(self) -> None:
        upstream, ref = self.make_upstream()
        data = self.valid_metadata(upstream, ref)
        data["checks"] = [[sys.executable, "-c", "import sys; print('child-out'); print('child-err', file=sys.stderr); sys.exit(17)"]]
        self.write_metadata("demo", data)
        python, blood = self.pair("pkg-check", "demo")
        self.assertEqual((python.returncode, blood.returncode), (17, 17))
        self.assertEqual(normalize(python.stdout), normalize(blood.stdout))
        self.assertEqual(normalize(python.stderr), normalize(blood.stderr))

    def test_missing_ambiguous_and_undeclared_unit_errors_match(self) -> None:
        for name, expected in (
            ("missing", "unit 'missing' not found"),
            ("shared", "unit 'shared' is ambiguous: overlays/shared, packages/shared"),
            ("declared", "unit 'declared' is undeclared (missing package-harness.json)"),
        ):
            with self.subTest(name=name):
                python, blood = self.pair("pkg-check", name)
                self.assertEqual((python.returncode, blood.returncode), (2, 2))
                self.assertEqual(python.stdout, blood.stdout)
                self.assertEqual(python.stderr, blood.stderr)
                self.assertIn(expected, blood.stderr)

    def test_invalid_metadata_returns_two_and_records_diagnostic_gaps(self) -> None:
        invalid_inputs = (
            "{",
            json.dumps({"source": "x", "ref": "HEAD", "patches": [], "checks": [], "extra": True}),
            json.dumps({"source": "x", "ref": "HEAD", "patches": []}),
            json.dumps({"source": "x", "ref": "HEAD", "patches": ["../escape.patch"], "checks": [["true"]]}),
        )
        for index, raw in enumerate(invalid_inputs):
            with self.subTest(index=index):
                (self.cwd / "package-harness.json").write_text(raw)
                python = invoke(self.oracle, self.cwd, "pkg-check", "demo")
                blood = invoke(self.blood_check, self.cwd, "demo")
                self.assertEqual((python.returncode, blood.returncode), (2, 2))
                self.assertIn("invalid metadata", python.stderr)
                if index in (1, 2):
                    self.assertEqual(python.stderr, blood.stderr)
                else:
                    self.assertIn("malformed JSON", blood.stderr) if index == 0 else self.assertIn("invalid harness values", blood.stderr)
                    self.assertNotEqual(python.stderr, blood.stderr)

    def test_launch_error_preserves_exit_and_shared_context_with_known_os_text_gap(self) -> None:
        upstream, ref = self.make_upstream()
        self.write_metadata("demo", {
            "source": str(upstream),
            "ref": ref,
            "patches": [],
            "checks": [["package-harness-no-such-executable"]],
        })
        python, blood = self.pair("pkg-check", "demo")
        self.assertEqual((python.returncode, blood.returncode), (2, 2))
        self.assertIn("failed to launch package-harness-no-such-executable in ", python.stderr)
        self.assertIn("failed to launch package-harness-no-such-executable in ", blood.stderr)
        self.assertNotEqual(python.stderr, blood.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
