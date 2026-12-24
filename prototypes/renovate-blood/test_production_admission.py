#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Run the unchanged admission suite through Blood and probe its transport boundaries."""

from contextlib import contextmanager
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import test_renovate_admission as reference  # noqa: E402

BINARY = HERE / "build" / "renovate-admission"
GIT = shutil.which("git")
CURL = shutil.which("curl")
BUN = shutil.which("bun")


def blood_cli(self, *args):
    return subprocess.run([BINARY, *args], cwd=self.repo, env=self.env, text=True,
                          capture_output=True, timeout=25, check=False)


class ProductionCases(reference.TypesAdmissionTests):
    cli = blood_cli

    def republish_fixture(self, original, change):
        self.git("checkout", "--detach", original)
        change()
        self.git("add", "--all")
        tree = self.git("write-tree")
        message = self.git("show", "-s", "--format=%B", original)
        sha = self.git("commit-tree", tree, "-p", self.base, "-m", message)
        self.branch = f"candidate/{self.base}/{sha}"
        self.git("push", "origin", f"{sha}:refs/heads/{self.branch}")
        self.git("checkout", "--detach", sha)
        self.git("checkout", "--detach", self.base)
        self.state["run"].update(head_branch=self.branch, head_sha=sha)
        self.state["record"]["sha"] = sha
        self.save()
        return sha

    def test_live_trusted_tree_gate_precedes_checkout_and_tools(self):
        original = self.candidate()
        marker = self.temp / "tools-invoked"
        base_marker = f"#!{sys.executable}\nfrom pathlib import Path\nPath({str(marker)!r}).touch()\nprint({str(self.temp)!r})\n"
        self.tool("nix", base_marker)

        def executable():
            (self.repo / reference.PACKAGE / "bun.nix").chmod(0o755)

        def symlink():
            link = self.repo / reference.PACKAGE / "bun.nix"
            link.unlink()
            link.symlink_to("bun.lock")

        cases = (
            (lambda: self.write("flake.nix", "{}\n"), "Candidate changes files outside the callstack dependency lane"),
            (lambda: self.write("flake.lock", "{}\n"), "Candidate changes files outside the callstack dependency lane"),
            (executable, "Executable dependency files are not allowed"),
            (symlink, "Candidate dependencies must be regular files"),
        )
        saved = deepcopy(self.state)
        for index, (change, reason) in enumerate(cases):
            self.state = deepcopy(saved)
            self.republish_fixture(original, change)
            result = self.landing()
            self.assertEqual((result.returncode, result.stdout), (1, ""))
            self.assertEqual(result.stderr.splitlines()[-1], f"Renovate admission held: {reason}")
            self.assertFalse(marker.exists(), "candidate invoked tools before object gate")
            self.assertEqual(self.git("rev-parse", "HEAD"), self.base)
            self.assertEqual(self.remote_main(), self.base)
            if index == 0:
                # Permanent reproduction: the unchanged oracle calls the inert
                # tool before refusing this same candidate. No real Nix runs.
                event = self.temp / "event.json"
                old = reference.TypesAdmissionTests.cli(self, "land", "--event", str(event))
                self.assertNotEqual(old.returncode, 0)
                self.assertTrue(marker.exists(), "legacy ordering failed to reproduce")
                marker.unlink()
                self.git("checkout", "--detach", self.base)

    def test_live_bun_jsonc_uses_trusted_base_checkout_and_no_token(self):
        if not BUN:
            self.skipTest("installed Bun executable required")
        original = self.candidate()
        lock = self.repo / reference.PACKAGE / "bun.lock"

        def jsonc_lock():
            lock.write_text("// fixture comment\n" + lock.read_text().rstrip()[:-1] + ",\n}\n")

        sha = self.republish_fixture(original, jsonc_lock)
        # The tool receives a valid, separately checked-out base; it never runs
        # from the candidate. Real Bun only executes the fixed JSONC parser.
        self.tool("nix", f"#!{sys.executable}\nimport os, subprocess\nfrom pathlib import Path\n"
                  f"assert not os.getenv('GH_TOKEN')\nassert Path.cwd() != Path({str(self.repo)!r})\n"
                  f"assert subprocess.check_output([{GIT!r}, 'rev-parse', 'HEAD'], text=True).strip() == {self.base!r}\n"
                  f"print({str(self.temp)!r})\n")
        self.tool("bun", f"#!{sys.executable}\nimport os, sys\nassert not os.getenv('GH_TOKEN')\n"
                  "assert sys.argv[1:] == ['-e', 'console.log(JSON.stringify(Bun.JSONC.parse(await Bun.stdin.text())))']\n"
                  f"os.execv({BUN!r}, [{BUN!r}] + sys.argv[1:])\n")
        outcome = self.landing()
        self.assertEqual(outcome.returncode, 0, outcome.stderr)
        self.assertEqual(self.remote_main(), sha)
        self.assertEqual(json.loads(outcome.stdout)["sha"], sha)

    @contextmanager
    def fake_http(self):
        calls = []
        fault = self.state.setdefault("http_fault", {})
        state = self.state
        base = self.base
        sha = state["record"]["sha"]

        class API(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                url = urlsplit(self.path)
                calls.append(self.path)
                if url.path.startswith("/registry/"):
                    if fault.get("registry_timeout"):
                        time.sleep(0.6)
                    version = "1.4.4"
                    result = {"time": {version: "2024-01-01T00:00:00Z"}}
                elif fault.get("github_5xx"):
                    self.send_error(503)
                    return
                else:
                    path = url.path.removeprefix("/repos/edmundmiller/dotfiles/")
                    query = parse_qs(url.query)
                    next_page = False
                    if (path, query.get("branch")) == ("actions/workflows/ci.yml/runs", [state["run"]["head_branch"]]):
                        result = {"workflow_runs": [state["run"]]}
                    elif path == f"actions/runs/{state['run']['id']}/attempts/{state['run']['run_attempt']}/jobs":
                        offset = int(query.get("page", ["1"])[0]) - 1
                        result = {"jobs": state["jobs"][offset:offset + 1]}
                        next_page = offset == 0
                    elif path == f"commits/{sha}/check-runs":
                        offset = int(query.get("page", ["1"])[0]) - 1
                        result = {"check_runs": state["checks"][offset:offset + 1]}
                        next_page = offset == 0
                    elif path == "actions/runs/7":
                        result = state["origin"]
                    elif path == "pulls" and "head" in query:
                        result = []
                    elif path == f"git/matching-refs/heads/candidate/{base}/":
                        result = []
                    else:
                        self.send_error(404, path)
                        return
                data = json.dumps(result).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                if not url.path.startswith("/registry/") and next_page:
                    self.send_header("Link", f"<{self.path}&page=2>; rel=\"next\"")
                self.end_headers()
                try:
                    self.wfile.write(data)
                except BrokenPipeError:
                    pass  # the timeout case closes its actual HTTP connection

        with ThreadingHTTPServer(("127.0.0.1", 0), API) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            endpoint = f"http://127.0.0.1:{server.server_port}"
            gh = self.tools / "gh"
            gh.rename(self.tools / "gh-original")
            self.tool("gh", f"#!{sys.executable}\n" + f"BASE = {endpoint!r}\n" + '''
from pathlib import Path
import json, os, sys
from urllib.request import ProxyHandler, build_opener
from urllib.error import URLError
args = sys.argv[1:]
if args[:2] == ['run', 'download']:
    original = Path(__file__).with_name('gh-original')
    os.execv(original, [str(original), *args])
assert args[:3] == ['api', '--hostname', 'github.com'], args
assert all(arg in ('--paginate', '--slurp') for arg in args[4:]), args
path = '/' + args[3]
pages = []
http = build_opener(ProxyHandler({}))
try:
    while path:
        assert path.startswith('/repos/') and not path.startswith('//'), path
        with http.open(BASE + path, timeout=2) as response:
            pages.append(json.load(response))
            link = response.headers.get('Link')
            path = link.split('>', 1)[0][1:] if '--paginate' in args and link else ''
except URLError as error:
    sys.exit(str(error))
print(json.dumps(pages if '--slurp' in args else pages[0]))
''')
            self.tool("curl", f"#!{sys.executable}\n" + f"BASE = {endpoint!r}\nCURL = {CURL!r}\n" + '''
import os, sys
assert not os.environ.get('GH_TOKEN')
assert sys.argv[1:-1] == ['--fail', '--silent', '--show-error', '--max-time', '30'], sys.argv
pkg = sys.argv[-1].removeprefix('https://registry.npmjs.org/')
os.execv(CURL, [CURL, '--noproxy', '*', '--fail', '--silent', '--show-error', '--max-time', '0.25', BASE + '/registry/' + pkg])
''')
            try:
                yield calls, fault
            finally:
                server.shutdown()
                worker.join(timeout=3)

    def test_live_http_timeout_5xx_and_pagination_fail_closed(self):
        self.state["prs"] = []
        self.state["origin"]["event"] = "workflow_dispatch"
        self.env.update(GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_REF="refs/heads/main", TYPES_VERSION="1.4.4")
        self.save()
        sha = self.candidate("1.4.4")
        with self.fake_http() as (calls, fault):
            fault["github_5xx"] = True
            five = self.cli("select", "--version", "1.4.4")
            self.assertEqual((five.returncode, five.stdout), (1, ""))
            self.assertIn("503", five.stderr)
            fault["github_5xx"] = False
            fault["registry_timeout"] = True
            timed = self.cli("select", "--version", "1.4.4")
            self.assertEqual((timed.returncode, timed.stdout), (1, ""))
            self.assertIn("Operation timed out", timed.stderr)
            self.assertEqual(self.remote_main(), self.base)
            fault["registry_timeout"] = False
            actual = self.landing()
            self.assertEqual(actual.returncode, 0, actual.stderr)
            self.assertEqual(self.remote_main(), sha)
            self.assertTrue(any("/jobs?" in path and "page=2" in path for path in calls), calls)
            self.assertTrue(any("/check-runs?" in path and "page=2" in path for path in calls), calls)

    def test_live_main_advances_between_final_read_and_push(self):
        sha = self.candidate()
        tree = self.git("rev-parse", f"{self.base}^{{tree}}")
        other = self.git("commit-tree", tree, "-p", self.base, "-m", "competing main")
        self.git("push", "origin", f"{other}:refs/heads/competing-fixture")
        self.tool("git", f"#!{sys.executable}\n" + f"GIT = {GIT!r}\nREMOTE = {str(self.temp / 'remote.git')!r}\n"
                  f"OTHER = {other!r}\nBASE = {self.base!r}\nSHA = {sha!r}\n" + '''
import os, subprocess, sys
args = sys.argv[1:]
if args == ['push', 'origin', SHA + ':refs/heads/main']:
    subprocess.run([GIT, '--git-dir', REMOTE, 'update-ref', 'refs/heads/main', OTHER, BASE], check=True)
os.execv(GIT, [GIT, *args])
''')
        actual = self.landing()
        self.assertNotEqual(actual.returncode, 0)
        self.assertEqual(actual.stdout, "")
        self.assertIn("Main rejected this fast-forward", actual.stderr)
        self.assertEqual(self.remote_main(), other)

    def test_live_rejected_and_lost_push_never_emit_receipts(self):
        sha = self.candidate()
        hook = self.temp / "reject-receive"
        hook.mkdir()
        receive = hook / "pre-receive"
        receive.write_text("#!/bin/sh\nexit 1\n")
        receive.chmod(0o755)
        remote = self.temp / "remote.git"
        subprocess.run([GIT, "--git-dir", remote, "config", "core.hooksPath", hook], env=self.env, check=True)
        actual = self.landing()
        self.assertEqual((actual.returncode, actual.stdout), (1, ""))
        self.assertIn("Push did not confirm success", actual.stderr)
        self.assertEqual(self.remote_main(), self.base)
        receive.write_text("#!/bin/sh\nexit 0\n")
        self.git("checkout", "--detach", self.base)
        self.tool("git", f"#!{sys.executable}\n" + f"GIT = {GIT!r}\nSHA = {sha!r}\n" + '''
import os, subprocess, sys
args = sys.argv[1:]
if args == ['push', 'origin', SHA + ':refs/heads/main']:
    subprocess.run([GIT, *args], check=True, capture_output=True)
    sys.exit('simulated lost response after server commit: ' + os.environ['GH_TOKEN'])
os.execv(GIT, [GIT, *args])
''')
        actual = self.landing()
        self.assertEqual((actual.returncode, actual.stdout), (1, ""))
        self.assertIn("simulated lost response after server commit: [redacted]", actual.stderr)
        self.assertNotIn(self.env["GH_TOKEN"], actual.stderr)
        self.assertIn("Remote ref identifies the candidate, but push compliance could not be confirmed", actual.stderr)
        self.assertEqual(self.remote_main(), sha, "the bare remote received the update; outcome was uncertain to the client")

    def test_live_select_runs_without_python_on_path(self):
        pure = self.temp / "native-tools"
        pure.mkdir()
        (pure / "git").symlink_to(GIT)
        for name, script in {
            "gh": "case \"$4\" in *'/pulls?'*|*'/matching-refs/'*) printf '[]\\n';; *) exit 88;; esac",
            "curl": "test -z \"${GH_TOKEN:-}\" || exit 88; printf '%s\\n' '{\"time\":{\"1.4.4\":\"2024-01-01T00:00:00Z\"}}'",
        }.items():
            path = pure / name
            path.write_text(f"#!/bin/sh\n{script}\n")
            path.chmod(0o755)
        self.env["PATH"] = str(pure)
        absent = subprocess.run(["/bin/sh", "-c", "command -v python3"], env=self.env, capture_output=True, check=False)
        self.assertNotEqual(absent.returncode, 0)
        result = self.cli("select", "--version", "1.4.4")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"selected": True, "base": self.base, "source": self.base,
                         "pr": None, "version": "1.4.4", "dependency": "@types/bun"})


def main():
    if not BINARY.is_file() or not GIT or not CURL:
        raise SystemExit("Build the Blood binary first and install Git/curl")
    scratch = HERE / "build"
    with tempfile.TemporaryDirectory(dir=scratch, prefix="admission-suite-") as isolated:
        home = Path(isolated) / "home"
        home.mkdir()
        # Every actual Git transport used by the unchanged suites is file-only.
        # The only HTTP connection is the explicitly bound loopback server.
        environment = {"PATH": os.environ["PATH"], "HOME": str(home), "TMPDIR": isolated,
                       "GIT_ALLOW_PROTOCOL": "file", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                       "PYTHONDONTWRITEBYTECODE": "1"}
        names = unittest.defaultTestLoader.getTestCaseNames(ProductionCases)
        selected = sys.argv[1:]
        with patch.dict(os.environ, environment, clear=True):
            fixture_cases = unittest.TestSuite(ProductionCases(name) for name in names if name.startswith("test_live_") and
                                              (not selected or any(term in name for term in selected)))
            if not selected:
                with patch.object(reference.TypesAdmissionTests, "cli", blood_cli):
                    original = unittest.defaultTestLoader.loadTestsFromModule(reference)
                    existing = unittest.TextTestRunner(verbosity=2).run(original)
                    if not existing.wasSuccessful():
                        return 1
            return not unittest.TextTestRunner(verbosity=2).run(fixture_cases).wasSuccessful()


if __name__ == "__main__":
    sys.exit(main())
