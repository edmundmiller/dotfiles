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
AUDIT_WRAPPER = os.environ["BLOOD_PKG_AUDIT"]
PYTHON_HARNESS = os.environ["PYTHON_HARNESS"]


def invoke(command: list[str], cwd: Path, *args: str, extra_env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PWD": str(cwd), **(extra_env or {})}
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
        self.blood_audit = [AUDIT_WRAPPER]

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

    def test_physical_cwd_and_file_directory_shapes_match_python(self) -> None:
        stale_pwd = {"PWD": str(self.root / "not-the-current-directory")}
        python = invoke(self.oracle, self.cwd, "pkg-list", extra_env=stale_pwd)
        blood = invoke(self.blood_list, self.cwd, extra_env=stale_pwd)
        self.assertEqual((python.returncode, python.stdout, python.stderr), (blood.returncode, blood.stdout, blood.stderr))

        invalid_roots = (
            {"flake": "directory", "packages": "directory", "overlays": "directory"},
            {"flake": "file", "packages": "file", "overlays": "directory"},
            {"flake": "file", "packages": "directory", "overlays": "file"},
        )
        for index, shapes in enumerate(invalid_roots):
            with self.subTest(root_shape=index), tempfile.TemporaryDirectory(prefix="package-harness-bad-root-") as temporary:
                cwd = Path(temporary)
                for name, shape in (("flake.nix", shapes["flake"]), ("packages", shapes["packages"]), ("overlays", shapes["overlays"])):
                    path = cwd / name
                    path.mkdir() if shape == "directory" else path.touch()
                python = invoke(self.oracle, cwd, "pkg-list")
                blood = invoke(self.blood_list, cwd)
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

    def test_directory_patch_and_metadata_are_rejected_before_effects(self) -> None:
        (self.cwd / "patch-directory").mkdir()
        self.write_metadata("demo", {
            "source": "file:///not-used",
            "ref": "HEAD",
            "patches": ["patch-directory"],
            "checks": [["false"]],
        })
        python = invoke(self.oracle, self.cwd, "pkg-check", "demo")
        blood = invoke(self.blood_check, self.cwd, "demo")
        self.assertEqual((python.returncode, python.stdout, python.stderr), (2, blood.stdout, blood.stderr))
        self.assertNotIn("+ git clone", blood.stdout)

        metadata = self.cwd / "package-harness.json"
        metadata.unlink()
        metadata.mkdir()
        python = invoke(self.oracle, self.cwd, "pkg-check", "demo")
        blood = invoke(self.blood_check, self.cwd, "demo")
        self.assertEqual((python.returncode, python.stdout, python.stderr), (2, blood.stdout, blood.stderr))
        self.assertIn("is undeclared", blood.stderr)
        self.assertNotIn("+ git clone", blood.stdout)

    def test_invalid_metadata_diagnostics_match_python(self) -> None:
        invalid_inputs = (
            "{",
            json.dumps({"source": "x", "ref": "HEAD", "patches": [], "checks": [], "extra": True}),
            json.dumps({"source": "x", "ref": "HEAD", "patches": []}),
            json.dumps({"source": "x", "ref": "HEAD", "patches": ["../escape.patch"], "checks": [["true"]]}),
            "[]",
            json.dumps({"source": "", "ref": "HEAD", "patches": [], "checks": [["true"]]}),
            json.dumps({"source": "x", "ref": "HEAD", "patches": "bad", "checks": [["true"]]}),
            json.dumps({"source": "x", "ref": "HEAD", "patches": [], "checks": []}),
            json.dumps({"source": "x", "ref": "HEAD", "patches": [], "checks": [["true"]], "directory": "../outside"}),
        )
        for index, raw in enumerate(invalid_inputs):
            with self.subTest(index=index):
                (self.cwd / "package-harness.json").write_text(raw)
                python = invoke(self.oracle, self.cwd, "pkg-check", "demo")
                blood = invoke(self.blood_check, self.cwd, "demo")
                self.assertEqual((python.returncode, blood.returncode), (2, 2))
                self.assertIn("invalid metadata", python.stderr)
                self.assertEqual(python.stderr, blood.stderr)

    def test_pkg_audit_matches_both_nix_derivation_json_shapes(self) -> None:
        fake_bin = self.root / "fake-bin"
        fake_bin.mkdir()
        nix = fake_bin / "nix"
        old_root = json.dumps({"/nix/store/a-app.drv": {
            "system": "x86_64-linux", "env": {"buildPhase": "build"},
            "outputs": {"out": {"path": "/nix/store/b-app"}},
            "inputDrvs": {"/nix/store/c-deps.drv": ["out"]}, "inputSrcs": ["/nix/store/d-src"],
        }})
        old_child = json.dumps({"/nix/store/c-deps.drv": {
            "system": "x86_64-linux", "env": {"pname": "deps", "out": "/nix/store/e-deps"},
            "outputs": {"out": {"hash": "fixed"}},
        }})
        new_root = json.dumps({"derivations": {"f-app.drv": {
            "system": "x86_64-linux", "env": {"buildPhase": "build"},
            "outputs": {"out": {"path": "g-app"}},
            "inputs": {"drvs": {"h-deps.drv": {"outputs": ["out"]}}, "srcs": ["i-src"]},
        }}})
        new_child = json.dumps({"derivations": {"h-deps.drv": {
            "system": "x86_64-linux", "env": {"pname": "deps", "out": "/nix/store/e-deps"},
            "outputs": {"out": {"hash": "fixed"}},
        }}})
        nix.write_text(
            "#!/bin/sh\n"
            "case \"$*\" in\n"
            f"  *a-app.drv*) printf '%s' '{old_root}' ;;\n"
            f"  *c-deps.drv*) printf '%s' '{old_child}' ;;\n"
            f"  *h-deps.drv*) printf '%s' '{new_child}' ;;\n"
            f"  *) printf '%s' '{new_root}' ;;\n"
            "esac\n"
        )
        nix.chmod(0o755)
        env = {"PATH": f"{fake_bin}{os.pathsep}{os.environ['PATH']}"}
        args = ("--against", "/nix/store/a-app.drv", "--expect-stable", "deps", "--expect-stable", "deps", "app")
        python = invoke(self.oracle, self.cwd, "pkg-audit", *args, extra_env=env)
        blood = invoke(self.blood_audit, self.cwd, *args, extra_env=env)
        self.assertEqual((python.returncode, python.stdout, python.stderr), (0, blood.stdout, blood.stderr))
        self.assertEqual(blood.returncode, 0)
        self.assertIn("stable deps e-deps", blood.stdout)
        self.assertIn("changed package g-app", blood.stdout)
        self.assertIn("changed source:src i-src", blood.stdout)

    def test_pkg_audit_help_matches_oracle(self) -> None:
        python = invoke(self.oracle, self.cwd, "pkg-audit", "--help")
        blood = invoke(self.blood_audit, self.cwd, "--help")
        self.assertEqual((python.returncode, python.stdout, python.stderr), (0, blood.stdout, blood.stderr))
        self.assertEqual(blood.returncode, 0)

    def test_pkg_audit_failed_nix_subprocess_matches_oracle(self) -> None:
        fake_bin = self.root / "fake-bin"
        fake_bin.mkdir()
        nix = fake_bin / "nix"
        nix.write_text("#!/bin/sh\necho nix-fixture-failed >&2\nexit 17\n")
        nix.chmod(0o755)
        env = {"PATH": f"{fake_bin}{os.pathsep}{os.environ['PATH']}"}
        args = ("--against", "/nix/store/a-app.drv", "app")
        python = invoke(self.oracle, self.cwd, "pkg-audit", *args, extra_env=env)
        blood = invoke(self.blood_audit, self.cwd, *args, extra_env=env)
        self.assertEqual((python.returncode, python.stdout, python.stderr), (17, blood.stdout, blood.stderr))

    def test_pkg_audit_expect_stable_fails_when_path_changes(self) -> None:
        fake_bin = self.root / "fake-bin"
        fake_bin.mkdir()
        nix = fake_bin / "nix"
        old = json.dumps({"/nix/store/a-app.drv": {
            "system": "x86_64-linux", "env": {}, "outputs": {"out": {"path": "/nix/store/a-out"}},
            "inputDrvs": {}, "inputSrcs": [],
        }})
        new = json.dumps({"derivations": {"b-app.drv": {
            "system": "x86_64-linux", "env": {}, "outputs": {"out": {"path": "/nix/store/b-out"}},
            "inputs": {"drvs": {}, "srcs": []},
        }}})
        nix.write_text(f"#!/bin/sh\ncase \"$*\" in *a-app.drv*) printf '%s' '{old}' ;; *) printf '%s' '{new}' ;; esac\n")
        nix.chmod(0o755)
        env = {"PATH": f"{fake_bin}{os.pathsep}{os.environ['PATH']}"}
        args = ("app", "--against", "/nix/store/a-app.drv", "--expect-stable", "package")
        python = invoke(self.oracle, self.cwd, "pkg-audit", *args, extra_env=env)
        blood = invoke(self.blood_audit, self.cwd, *args, extra_env=env)
        self.assertEqual((python.returncode, python.stdout, python.stderr), (1, blood.stdout, blood.stderr))
        self.assertEqual(blood.returncode, 1)

    def test_launch_error_diagnostic_matches_python(self) -> None:
        upstream, ref = self.make_upstream()
        self.write_metadata("demo", {
            "source": str(upstream),
            "ref": ref,
            "patches": [],
            "checks": [["package-harness-no-such-executable"]],
        })
        python, blood = self.pair("pkg-check", "demo")
        self.assertEqual((python.returncode, blood.returncode), (2, 2))
        self.assertEqual(normalize(python.stderr), normalize(blood.stderr))


if __name__ == "__main__":
    unittest.main(verbosity=2)
