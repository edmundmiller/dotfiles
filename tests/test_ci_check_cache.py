"""Candidate cache confidentiality, provenance and cache-miss behavior."""

import base64
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile
import textwrap
import unittest
from unittest.mock import patch
import zipfile

from scripts import ci_check_cache as cache


class CheckCacheTests(unittest.TestCase):
    def setUp(self):
        self.sha, self.base = "a" * 40, "b" * 40
        self.url = "https://github.com/edmundmiller/dotfiles/actions/runs/123"
        self.run = dict(
            run_attempt=2,
            repository=dict(full_name="edmundmiller/dotfiles"),
            head_repository=dict(full_name="edmundmiller/dotfiles"),
        )
        self.artifact = dict(
            id=456,
            expired=False,
            size_in_bytes=600,
            name=f"{cache.VERSION}-{self.sha}-2",
        )
        self.entry = dict(
            check="done-delivery-tests",
            kind="regular",
            deriver="",
            path="/nix/store/" + "0" * 32 + "-done-delivery-tests",
        )
        self.entry["export"] = base64.b64encode(
            cache.empty_export(self.entry["path"], "regular", "")
        ).decode()
        self.addCleanup(patch.stopall)
        patch.dict(
            os.environ,
            dict(
                GITHUB_SHA=self.sha,
                VALIDATION_BASE=self.base,
                GITHUB_EVENT_NAME="push",
                GITHUB_REF="refs/heads/main",
            ),
        ).start()
        patch.object(cache.candidate_ci, "git", return_value=self.sha).start()

    def archive(self, entries):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as zipped:
            zipped.writestr(
                "checks.json", json.dumps(dict(version=cache.VERSION, entries=entries))
            )
        return data.getvalue()

    def restore(self, entries=None, denial=None):
        def api(endpoint):
            if "/artifacts?" in endpoint:
                return dict(artifacts=[self.artifact])
            return self.run

        imported = []
        with (
            patch.object(
                cache.candidate_ci,
                "passing_candidate",
                side_effect=denial,
                return_value=self.url,
            ),
            patch.object(cache.candidate_ci, "github", side_effect=api),
            patch.object(
                cache.subprocess,
                "check_output",
                return_value=self.archive([self.entry] if entries is None else entries),
            ),
            patch.object(
                cache.subprocess,
                "run",
                side_effect=lambda *a, **kw: imported.append(kw["input"]),
            ),
            patch.object(cache.sys, "argv", ["ci_check_cache", "restore"]),
            contextlib.redirect_stdout(io.StringIO()) as output,
        ):
            result = cache.main()
        self.assertEqual(result, 0)
        return imported, output.getvalue()

    def test_restore_workflow_step_preserves_source_files(self):
        source = Path(__file__).resolve().parents[1]
        workflow = (source / ".github/workflows/ci.yml").read_text()
        step = workflow.split(
            "      - name: Restore exact successful candidate check outputs\n", 1
        )[1].split("      - name:", 1)[0]
        command = shlex.split(step.split("        run: ", 1)[1].splitlines()[0])
        env = os.environ.copy()
        env.pop("PYTHONDONTWRITEBYTECODE", None)
        env["GITHUB_EVENT_NAME"] = "workflow_dispatch"
        for key, value in re.findall(r"^          (\w+): (.+)$", step, re.MULTILINE):
            if "${{" not in value:
                env[key] = value.strip("\"'")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "scripts").mkdir()
            for name in ("ci_check_cache.py", "candidate_ci.py", "validation.py"):
                shutil.copyfile(source / "scripts" / name, root / "scripts" / name)
            before = {path.relative_to(root) for path in root.rglob("*")}
            subprocess.run(
                command, cwd=root, env=env, check=True, capture_output=True, text=True
            )
            self.assertEqual(
                {path.relative_to(root) for path in root.rglob("*")}, before
            )

    def test_compiler_budget_exists_before_nix_installer_builds(self):
        source = Path(__file__).resolve().parents[1]
        workflow = (source / ".github/workflows/ci.yml").read_text()
        before_installer = workflow.split("      - uses: DeterminateSystems/nix-installer-action@", 1)[0]
        marker = "      - name: Forward compiler memory budget into Nix sandboxes\n"
        self.assertIn(marker, before_installer, "The installer builds with extra-sandbox-paths already configured")
        step = before_installer.split(marker, 1)[1].split("      - ", 1)[0]
        command = textwrap.dedent(step.split("        run: |\n", 1)[1])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            # This Ubuntu-only step must also be testable on Darwin and in Nix sandboxes.
            (root / "meminfo").write_text("MemTotal: 16777216 kB\n")
            (root / "membership").write_text("0::/job\n")
            (root / "cgroup/job").mkdir(parents=True)
            (root / "cgroup/job/memory.max").write_text("max\n")
            (root / "cgroup/memory.max").write_text("3221225472\n")
            script = (source / "packages/bend/memory-limit.sh").read_text()
            script = script.replace("/proc/meminfo", str(root / "meminfo"))
            script = script.replace("/proc/self/cgroup", str(root / "membership"))
            script = script.replace("/sys/fs/cgroup", str(root / "cgroup"))
            script = script.replace("/etc/nix/bend-memory-max", str(root / "nix/bend-memory-max"))
            (root / "packages/bend").mkdir(parents=True)
            (root / "packages/bend/memory-limit.sh").write_text(script)
            tools = root / "bin"
            tools.mkdir()
            sudo = tools / "sudo"
            sudo.write_text(f"#!{shutil.which('bash')}\nexec \"$@\"\n")
            sudo.chmod(0o755)
            subprocess.run(
                [shutil.which("bash"), "-euc", command.replace("/etc/nix", str(root / "nix"))],
                cwd=root,
                env=os.environ | {"PATH": f"{tools}:{os.environ['PATH']}"},
                check=True, capture_output=True, text=True,
            )
            budget = root / "nix/bend-memory-max"
            self.assertEqual(int(budget.read_text()), 3 * 1024 ** 3)
            self.assertEqual(budget.stat().st_mode & 0o777, 0o444)

    def test_public_hey_export_drops_previous_runtime_roots(self):
        workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/ci.yml").read_text()
        step = workflow.split("      - name: Export public Hey outputs\n", 1)[1].split("      - name:", 1)[0]
        command = textwrap.dedent(step.split("        run: |\n", 1)[1])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            restored = root / "public-hey-cache"
            restored.mkdir()
            (restored / "old-runtime").touch()
            tools = root / "bin"
            tools.mkdir()
            nix = tools / "nix"
            nix.write_text(
                f"#!{shutil.which('bash')}\nset -eu\n"
                'if [[ "$1" == path-info ]]; then exit 0; fi\n'
                'cache=${3#file://}; cache=${cache%%\\?*}\n'
                'mkdir -p "$cache"\nshift 3\n'
                'for output in "$@"; do touch "$cache/${output##*/}"; done\n'
            )
            nix.chmod(0o755)
            for runtime in ("current-runtime", "next-runtime"):
                subprocess.run(
                    [shutil.which("bash"), "-euc", command],
                    env=os.environ | {
                        "PATH": f"{tools}:{os.environ['PATH']}",
                        "RUNNER_TEMP": str(root),
                        "GITHUB_OUTPUT": str(root / "outputs"),
                        "HEY_RUNTIME": f"/nix/store/{runtime}",
                        "HEY_COMPILER": "/nix/store/blood-compiler",
                        "HEY_VERIFY": "/nix/store/blood-verify",
                    },
                    check=True, capture_output=True, text=True,
                )
                self.assertEqual({path.name for path in restored.iterdir()}, {runtime, "blood-compiler", "blood-verify"})

    def test_successful_candidate_imports_empty_output(self):
        imported, output = self.restore()
        self.assertEqual(imported, [base64.b64decode(self.entry["export"])])
        self.assertIn("imported 1 empty outputs", output)
        self.assertIn(self.url, output)

    def test_main_cache_imports_only_validated_outputs_on_trusted_main_pushes(self):
        scenarios = (
            ("valid", {}, [self.entry], cache.VERSION),
            ("private", {}, [self.entry, self.entry | {"private": "PRIVATE-SENTINEL"}], cache.VERSION),
            ("event", {"GITHUB_EVENT_NAME": "pull_request"}, [self.entry], cache.VERSION),
            ("ref", {"GITHUB_REF": "refs/heads/candidate/x/y"}, [self.entry], cache.VERSION),
            ("repo", {"GITHUB_REPOSITORY": "attacker/dotfiles"}, [self.entry], cache.VERSION),
            ("sha", {"GITHUB_SHA": "c" * 40}, [self.entry], cache.VERSION),
            ("version", {}, [self.entry], "unknown"),
            ("oversize", {}, [self.entry], cache.VERSION),
            ("missing", {}, [self.entry], cache.VERSION),
        )
        for label, env, entries, version in scenarios:
            with self.subTest(label=label), tempfile.TemporaryDirectory() as directory:
                source = Path(directory) / "checks.json"
                source.write_text(json.dumps(dict(version=version, entries=entries)))
                if label == "oversize":
                    source.write_bytes(b" " * (cache.LIMIT + 1))
                elif label == "missing":
                    source.unlink()
                imported = []
                with (
                    patch.dict(os.environ, {"GITHUB_REPOSITORY": "edmundmiller/dotfiles"} | env),
                    patch.object(cache.sys, "argv", ["ci_check_cache", "restore-main", directory]),
                    patch.object(cache.subprocess, "run", side_effect=lambda *a, **kw: imported.append(kw["input"])),
                    contextlib.redirect_stdout(io.StringIO()) as output,
                ):
                    self.assertEqual(cache.main(), 0)
                self.assertEqual(imported, [base64.b64decode(self.entry["export"])] if label == "valid" else [])
                self.assertIn("imported 1 empty outputs" if label == "valid" else "normal validation still required", output.getvalue())

    def test_small_selections_preserve_only_validated_previous_cache_entries(self):
        for private in (False, True):
            with self.subTest(private=private), tempfile.TemporaryDirectory() as directory:
                source = Path(directory) / "checks.json"
                entry = self.entry | ({"private": "PRIVATE-SENTINEL"} if private else {})
                source.write_text(json.dumps(dict(version=cache.VERSION, entries=[entry])))
                cache.save(directory, [])
                payload = source.read_text()
                self.assertEqual(json.loads(payload)["entries"], [] if private else [self.entry])
                self.assertNotIn("PRIVATE-SENTINEL", payload)

    def test_untrusted_or_unavailable_sources_are_cache_misses(self):
        scenarios = [
            ("event", "pull_request"),
            ("ref", "refs/heads/candidate/x/y"),
            ("sha", "c" * 40),
            ("repo", "attacker/dotfiles"),
            ("expired", True),
            ("attempt", "1"),
            ("denial", ValueError("Latest exact-candidate CI is not successful")),
            ("denial", subprocess.TimeoutExpired("gh", 30)),
            ("denial", [self.url, ValueError("A rerun started during download")]),
        ]
        for field, value in scenarios:
            with self.subTest(field=field, value=value):
                original_run, original_artifact = (
                    copy.deepcopy(self.run),
                    self.artifact.copy(),
                )
                env = os.environ.copy()
                if field in ("event", "ref", "sha"):
                    os.environ[
                        {
                            "event": "GITHUB_EVENT_NAME",
                            "ref": "GITHUB_REF",
                            "sha": "GITHUB_SHA",
                        }[field]
                    ] = value
                elif field == "repo":
                    self.run["head_repository"]["full_name"] = value
                elif field == "expired":
                    self.artifact["expired"] = value
                elif field == "attempt":
                    self.artifact["name"] = f"{cache.VERSION}-{self.sha}-{value}"
                imported, output = self.restore(
                    denial=value if field == "denial" else None
                )
                self.assertEqual(imported, [])
                self.assertIn("normal validation still required", output)
                self.run, self.artifact = original_run, original_artifact
                os.environ.clear()
                os.environ.update(env)

    def test_private_payload_or_metadata_rejects_entire_artifact(self):
        for field, value in (
            (
                "export",
                base64.b64encode(
                    base64.b64decode(self.entry["export"]) + b"PRIVATE-SENTINEL"
                ).decode(),
            ),
            ("path", "/nix/store/" + "0" * 32 + "-private-source"),
            ("deriver", "/nix/store/" + "0" * 32 + "-private-source.drv"),
            ("kind", "symlink"),
            ("private", "PRIVATE-SENTINEL"),
        ):
            with self.subTest(field=field):
                bad = self.entry | {field: value}
                imported, output = self.restore(entries=[self.entry, bad])
                self.assertEqual(imported, [])
                self.assertIn("normal validation still required", output)

    def test_nonempty_executable_and_symlink_outputs_are_not_published(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            private = root / "private"
            private.write_text("PRIVATE-SENTINEL")
            executable = root / "executable"
            executable.touch(mode=0o755)
            link = root / "link"
            link.symlink_to(private)
            nonempty_dir = root / "source"
            nonempty_dir.mkdir()
            (nonempty_dir / "input").write_text("PRIVATE-SENTINEL")
            cache.save(
                root / "cache",
                [
                    f"done-delivery-tests={p}"
                    for p in (private, executable, link, nonempty_dir)
                ],
            )
            payload = (root / "cache/checks.json").read_text()
            self.assertEqual(json.loads(payload)["entries"], [])
            self.assertNotIn("PRIVATE-SENTINEL", payload)

    def test_validation_exit_status_and_secret_cleanup(self):
        workflow = (
            Path(__file__).resolve().parents[1] / ".github/workflows/ci.yml"
        ).read_text()
        script = textwrap.dedent(
            workflow.split("      - name: Validate (same runner as hey check)\n", 1)[1]
            .split("        run: |\n", 1)[1]
            .split("      - name:", 1)[0]
        )
        for status, package_builds in ((0, "false"), (17, "false"), (0, "true")):
            with (
                self.subTest(status=status, package_builds=package_builds),
                tempfile.TemporaryDirectory() as directory,
            ):
                trace = Path(directory) / "trace"
                fixture = (
                    'nix() { printf "%s\\n" "$*" > "$TRACE"; return "$STATUS"; }\n'
                )
                result = subprocess.run(
                    ["bash", "-e", "-c", fixture + script],
                    env=os.environ
                    | {
                        "NIX_GITHUB_TOKEN": "fixture-github",
                        "REX_TOKEN": "fixture-rex",
                        "VALIDATION_PACKAGE_BUILDS": package_builds,
                        "RUNNER_TEMP": directory,
                        "TRACE": str(trace),
                        "STATUS": str(status),
                    },
                    capture_output=True,
                )
                self.assertEqual(result.returncode, status, result.stderr)
                self.assertEqual(
                    trace.read_text().strip(),
                    "shell .#validation-tools --command python3 scripts/validation.py --ci"
                    + (" --package-builds" if package_builds == "true" else ""),
                )
                self.assertEqual(list(Path(directory).glob("rex-netrc.*")), [])


if __name__ == "__main__":
    unittest.main()
