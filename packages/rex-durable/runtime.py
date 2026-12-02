"""Opt-in Pi sessions and serialized entry points for the pinned Rex watcher."""

import argparse
import fcntl
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import uuid


def state_root():
    return Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "rex-durable"


def private_dir(path):
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.chmod(0o700)


def locked(path):
    handle = path.open("a")
    path.chmod(0o600)
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        raise RuntimeError(f"already running: {path}") from None
    return handle


def wait_child(argv, lock):
    # Keep the lock in the child too, including if this supervisor is killed.
    child = subprocess.Popen(argv, pass_fds=(lock.fileno(),))
    previous = signal.signal(signal.SIGTERM, lambda *_: child.terminate())
    try:
        while True:
            try:
                return child.wait()
            except KeyboardInterrupt:
                # Both processes receive the terminal's interrupt. Retain the
                # lock until Pi actually exits rather than orphaning it.
                continue
    finally:
        signal.signal(signal.SIGTERM, previous)


def pi(arguments):
    parser = argparse.ArgumentParser(description="Start a durable interactive Pi conversation.", allow_abbrev=False)
    session = parser.add_mutually_exclusive_group()
    session.add_argument("--session", type=Path)
    session.add_argument("--new-session", type=Path, help=argparse.SUPPRESS)
    for option in ("provider", "model", "thinking", "name"):
        parser.add_argument(f"--{option}")
    opts = parser.parse_args(arguments)
    executable = shutil.which("pi")
    if not executable:
        raise RuntimeError("pi is not on PATH")
    directory = state_root().resolve() / "pi"
    private_dir(directory)
    options = []
    for option in ("provider", "model", "thinking", "name"):
        value = getattr(opts, option)
        if value is not None:
            options.extend([f"--{option}", value])
    path = opts.session or opts.new_session
    if path is None:
        # Make the exact identity visible in argv even before Pi writes a file.
        path = directory / f"{uuid.uuid4()}.jsonl"
        os.execv(sys.executable, [sys.executable, __file__, "pi", "--new-session", str(path), *options])
    path = path.resolve()
    if path.parent != directory or path.suffix != ".jsonl":
        raise RuntimeError("only transcripts owned by rex-durable-pi can be resumed")
    if opts.session and not path.is_file():
        raise RuntimeError(f"transcript missing; refusing to start a new conversation: {path}")
    if opts.new_session and path.exists():
        raise RuntimeError(f"transcript already exists; use --session: {path}")
    with locked(path.with_suffix(".lock")) as lock:
        for suffix in (".active", ".disabled"):
            Path(str(path) + suffix).unlink(missing_ok=True)
        os.environ["REX_DURABLE_TRANSCRIPT"] = str(path)
        extension = str(Path(__file__).with_name("identity.ts"))
        return wait_child([executable, "--session", str(path), "--extension", extension, *options], lock)


def rex_binary():
    found = shutil.which("rex")
    if found:
        return found
    for root in (Path("/Applications"), Path.home() / "Applications"):
        cli = root / "Rex Beta.app/Contents/Helpers/Rex Server.rex/Contents/MacOS/rex"
        if cli.is_file():
            return str(cli)
    cli = Path.home() / "Library/Application Support/com.superlogical.rex/RexServer/Versions/Current/Rex Server.app/Contents/MacOS/rex"
    if cli.is_file():
        return str(cli)
    raise RuntimeError("cannot find the Rex CLI")


def run(arguments):
    allowed = {"mode", "server", "state_dir", "from", "name", "dry_run", "yes", "notify", "verbose", "palette", "programs"}
    opts = {}
    for argument in arguments:
        key, separator, value = argument.partition("=")
        if not separator or key not in allowed or key in opts:
            raise RuntimeError(f"unknown or repeated option: {argument}")
        opts[key] = value
    mode = opts.setdefault("mode", "status")
    if mode not in {"watch", "status", "save", "startup", "reopen", "repair", "checkpoint", "rebuild", "version"}:
        raise RuntimeError(f"unknown mode: {mode}")
    server = opts.get("server") or os.environ.get("REX_SERVER")
    if server and not server.startswith("unix://"):
        raise RuntimeError("run rex-durable beside its server; only local unix:// endpoints are supported")
    if server:
        opts["server"] = server
    # A separate state root is mandatory for a non-default server. Never let
    # an isolated test or another local socket overwrite the default snapshot.
    if server and "state_dir" not in opts:
        raise RuntimeError("pass state_dir=... for an explicit server")
    directory = Path(opts.get("state_dir", state_root())).expanduser().resolve()
    private_dir(directory)
    opts["state_dir"] = str(directory)
    command = [rex_binary(), "--autostart=false"]
    if server:
        command.extend(["--server", server])
    script = Path(__file__).with_name("durable.lua")
    command.extend(["do", str(script)])
    if mode == "watch":
        command.append("--all")
    command.extend(f"{key}={value}" for key, value in opts.items())
    command.extend([
        f"runner={Path(__file__).parents[2] / 'bin/rex-durable'}",
        f"pi_launcher={Path(__file__).parents[2] / 'bin/rex-durable-pi'}",
        f"argv_helper={Path(__file__).parents[2] / 'bin/rex-durable-argv'}",
        f"pi_dir={state_root().resolve() / 'pi'}",
    ])
    # A watcher schedules short operations through this same entry point.
    # Its lifetime lock is distinct from their serialization lock.
    with locked(directory / ("watch.lock" if mode == "watch" else "operation.lock")) as lock:
        return wait_child(command, lock)


def main():
    os.umask(0o077)
    action, *arguments = sys.argv[1:]
    try:
        if action == "pi":
            return pi(arguments)
        if action == "run":
            return run(arguments)
        if action == "argv":
            import psutil

            sys.stdout.buffer.write(b"\0".join(os.fsencode(word) for word in psutil.Process(int(arguments[0])).cmdline()) + b"\0")
            return 0
        raise RuntimeError(f"unknown action: {action}")
    except (RuntimeError, OSError) as error:
        print(f"rex-durable: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
