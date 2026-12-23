"""Disposable Rex/jj samples for the dotfiles-owned workspace launcher."""

import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "config/rex/jj-workspace.py"


class RexSample:
    def __init__(self, root, operation, command):
        self.root = root
        self.operation = operation
        self.repo = root / "repo with spaces"
        self.bin = root / "bin"
        self.endpoint = f"unix://{root}/server.sock"
        self.ready = root / "ready.json"
        self.server = None
        self.original = None
        self.command = command

    def run(self, *command, cwd=None):
        return subprocess.check_output(
            command,
            cwd=cwd or self.repo,
            env=self.env,
            text=True,
            stderr=subprocess.PIPE,
            timeout=15,
        ).strip()

    def setup(self, log):
        for directory in (self.repo, self.bin, self.root / "home", self.root / "tmp"):
            directory.mkdir()
        for name in ("git", "jj", "sh"):
            executable = shutil.which(name)
            if not executable:
                raise FileNotFoundError(f"Rex benchmarks require {name}")
            (self.bin / name).symlink_to(executable)
        (self.bin / "python3").symlink_to(sys.executable)
        rex = shutil.which("rex")
        if not rex:
            raise FileNotFoundError("Rex benchmarks require rex")
        # Resolve once before timing; the benchmark PATH excludes Nix.
        hey = subprocess.check_output(
            ["nix", "build", "--no-link", "--print-out-paths", "--no-write-lock-file", f"{ROOT}#hey"],
            text=True,
        ).strip()
        for name, argv in {
            "rex": [rex, "--autostart=false", "-S", self.endpoint],
            "agent-run": [f"{hey}/bin/agent-run"],
        }.items():
            wrapper = self.bin / name
            wrapper.write_text("#!/bin/sh\nexec " + shlex.join(argv) + ' "$@"\n')
            wrapper.chmod(0o755)
        agent = self.root / "agent"
        agent.write_text(
            f"#!{sys.executable}\n"
            "import json, os, pathlib, time\n"
            f"ready = pathlib.Path({str(self.ready)!r})\n"
            "pending = ready.with_suffix('.tmp')\n"
            "pending.write_text(json.dumps({'cwd': str(pathlib.Path.cwd()), 'pid': os.getpid()}))\n"
            "pending.replace(ready)\n"
            "time.sleep(600)\n"
        )
        agent.chmod(0o755)
        self.env = {
            "HOME": str(self.root / "home"),
            "PATH": str(self.bin),
            "SHELL": "/bin/sh",
            "LC_ALL": "C",
            "TERM": "xterm-256color",
            "TMPDIR": str(self.root / "tmp"),
            "XDG_CONFIG_HOME": str(self.root / "config"),
            "XDG_DATA_HOME": str(self.root / "data"),
            "XDG_STATE_HOME": str(self.root / "state"),
            "XDG_CACHE_HOME": str(self.root / "cache"),
            "JJ_CONFIG": str(self.root / "jj.toml"),
            "AGENT": str(agent),
        }
        (self.root / "jj.toml").write_text(
            '[user]\nname = "Benchmark"\nemail = "bench@example.invalid"\n'
            '[signing]\nbehavior = "drop"\n'
        )
        self.run("jj", "git", "init", "--colocate", str(self.repo))
        (self.repo / "value.txt").write_text("committed base\n")
        self.run("jj", "commit", "-m", "benchmark base")
        self.run("jj", "bookmark", "create", "main", "-r", "@-")
        self.base = self.run("jj", "log", "-r", "main", "--no-graph", "-T", "commit_id")
        self.primary = self.run("jj", "log", "-r", "@", "--no-graph", "-T", "change_id")
        (self.repo / "value.txt").write_text("uncommitted primary\n")
        config = self.root / "init.lua"
        config.write_text("")
        self.server = subprocess.Popen(
            [
                rex,
                "server",
                "run",
                "--listen",
                self.endpoint,
                "--state-dir",
                str(self.root / "server-state"),
                "--config",
                str(config),
            ],
            env=self.env,
            stdout=log,
            stderr=log,
        )
        deadline = time.monotonic() + 15
        while True:
            try:
                self.run("rex", "whoami", "--json")
                break
            except subprocess.CalledProcessError:
                if self.server.poll() is not None or time.monotonic() >= deadline:
                    raise
                time.sleep(0.02)
        paths = {"{repo}": str(self.repo)}
        if self.operation == "rex-open":
            output = self.run(
                sys.executable,
                str(HELPER),
                "new",
                "bench-task",
                "--repo",
                str(self.repo),
                "--base",
                "main",
            )
            self.wait_ready(output.encode())
            self.validate(output.encode())
            self.original = json.loads(output)
            # Session labels are user-editable; reopening must use the saved ID.
            self.run("rex", "session", "rename", self.original["session_id"], "renamed")
            paths["{workspace}"] = self.original["workspace"]
        self.command = [paths.get(arg, arg) for arg in self.command]

    def wait_ready(self, output, timeout=10):
        state = json.loads(output)
        if not isinstance(state, dict) or not isinstance(state.get("workspace"), str):
            raise TypeError("workspace command did not return a workspace")
        deadline = time.monotonic() + timeout
        while not self.ready.exists():
            if time.monotonic() >= deadline:
                raise subprocess.TimeoutExpired(self.command, timeout)
            time.sleep(0.005)
        ready = json.loads(self.ready.read_text())
        if ready["cwd"] != state["workspace"]:
            raise ValueError("terminal started in the wrong checkout")
        os.kill(ready["pid"], 0)

    def validate(self, output):
        state = json.loads(output)
        workspace = Path(state["workspace"])
        if (
            not workspace.is_relative_to(self.root)
            or state["endpoint"] != self.endpoint
        ):
            raise ValueError("workspace escaped the isolated fixture")
        if (workspace / "value.txt").read_text() != "committed base\n":
            raise ValueError("workspace did not start from the committed base")
        if (
            self.run(
                "jj", "log", "-r", "@-", "--no-graph", "-T", "commit_id", cwd=workspace
            )
            != self.base
        ):
            raise ValueError("workspace has the wrong parent")
        revision = self.run(
            "jj", "log", "-r", "@", "--no-graph", "-T", "change_id", cwd=workspace
        )
        if (
            self.run(
                "jj",
                "log",
                "-r",
                "bench-task",
                "--no-graph",
                "-T",
                "change_id",
                cwd=workspace,
            )
            != revision
        ):
            raise ValueError("task bookmark does not point at the workspace")
        if (self.repo / "value.txt").read_text() != "uncommitted primary\n" or self.run(
            "jj",
            "--ignore-working-copy",
            "log",
            "-r",
            "@",
            "--no-graph",
            "-T",
            "change_id",
        ) != self.primary:
            raise ValueError("primary checkout changed")
        receipt_path = Path(state["receiptPath"])
        if not receipt_path.is_relative_to(self.root / "state"):
            raise ValueError("receipt escaped the isolated fixture")
        receipt = json.loads(receipt_path.read_text())
        if (
            receipt["workspaceRoot"] != str(workspace)
            or receipt["runtime"] != self.env["AGENT"]
        ):
            raise ValueError(
                "receipt does not describe the selected workspace and executable"
            )
        saved = json.loads((workspace / ".jj/rex-session.json").read_text())
        if saved != {key: value for key, value in state.items() if key != "reused"}:
            raise ValueError("workspace session was not recorded")
        sessions = json.loads(self.run("rex", "ls", "--json"))["sessions"]
        if len(sessions) != 1 or sessions[0]["session_id"] != state["session_id"]:
            raise ValueError("session missing or duplicated")
        if self.original is not None:
            if (
                not state["reused"]
                or state["session_id"] != self.original["session_id"]
                or state["receiptPath"] != self.original["receiptPath"]
            ):
                raise ValueError("reopen replaced the live session or receipt")
        elif state["reused"]:
            raise ValueError("new workspace unexpectedly reused a session")

    def close(self):
        if self.server is not None and self.server.poll() is None:
            try:
                self.run("rex", "server", "stop")
            finally:
                try:
                    self.server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.server.terminate()
                    try:
                        self.server.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        self.server.kill()
                        self.server.wait()


@contextmanager
def rex_sample(operation, command):
    # Keep Unix socket paths short on macOS. Nothing uses the live Rex endpoint.
    with tempfile.TemporaryDirectory(prefix="bench-rex-", dir="/tmp") as directory:
        root = Path(directory).resolve()
        with (root / "server.log").open("w") as log:
            sample = RexSample(root, operation, command)
            try:
                sample.setup(log)
                yield sample
            finally:
                sample.close()
