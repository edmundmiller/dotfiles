# /// script
# requires-python = ">=3.11"
# dependencies = ["pyte==0.8.2"]
# ///
"""Compare settled terminal cells rather than timing-dependent escape streams."""

import difflib
import os
import pty
import select
import subprocess
import sys
import tempfile
import termios
import time
from pathlib import Path

import pyte


def run(executable, root, rex):
    log = rex.parent / "calls"
    log.write_text("")
    master, slave = pty.openpty()
    termios.tcsetwinsize(slave, (40, 140))
    env = {
        "HOME": str(rex.parent),
        "PATH": os.environ["PATH"],
        "TERM": "xterm-256color",
        "REX_SESSION": "session:test",
        "REX_BLOCK": "block:self",
        "REX_BIN": str(rex),
        "FILE_VIEWER_NO_UPDATE_CHECK": "1",
    }
    process = subprocess.Popen(
        [executable], cwd=root, env=env, stdin=slave, stdout=slave, stderr=slave
    )
    os.close(slave)
    screen = pyte.Screen(140, 40)
    stream = pyte.ByteStream(screen)
    frames = []
    try:
        for marker, keys in [
            ("after_marker", b"Z"),
            ("zoom --on", b"Z"),
            ("zoom --off", b"W"),
            ("Switch", b"qq"),
        ]:
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                if select.select([master], [], [], 0.1)[0]:
                    stream.feed(os.read(master, 65536))
                elif marker in log.read_text() or marker in "\n".join(screen.display):
                    break
            else:
                raise TimeoutError((marker, screen.display, log.read_text()))
            frames.extend(screen.display)
            os.write(master, keys)
        assert process.wait(10) == 0
        assert "before_marker" in "\n".join(frames[:40])
        calls = log.read_text().splitlines()
        assert len(calls) == 6 and all(
            call.startswith("--autostart=false ") and "block:self" not in call
            for call in calls
        ), calls
        return frames + calls
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
        os.close(master)


with tempfile.TemporaryDirectory() as directory:
    home = Path(directory).resolve()
    root = home / "work tree"
    root.mkdir()

    def git(*args):
        return subprocess.check_output(["git", "-C", root, *args])

    git("init", "-q")
    example = root / "example.txt"
    example.write_text("before_marker\n")
    git("add", "example.txt")
    git(
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.org",
        "commit",
        "--no-gpg-sign",
        "-qm",
        "seed",
    )
    example.write_text("after_marker\n")
    before = git("diff")
    rex = home / "rex"
    rex.write_text(r"""#!/bin/sh
echo "$*" >> "$HOME/calls"
case "$*" in
  *'block ls'*) echo '{"blocks":[{"block_id":"block:self","flavor":"com.superlogical.terminal.shell"},{"block_id":"block:other","flavor":"com.superlogical.terminal.shell"}]}' ;;
  *program_status) echo '{"records":[{"state":"idle"},{"state":"working"}]}' ;;
  *process) echo '{}' ;;
  *pwd) printf '{"pwd":"file://host%s/work%%20tree"}\n' "$HOME" ;;
  *) exit 1 ;;
esac
""")
    rex.chmod(0o700)
    original = run(sys.argv[1], root, rex)
    assert git("diff") == before
    candidate = run(sys.argv[2], root, rex)
    assert git("diff") == before
    if candidate != original:
        raise SystemExit("\n".join(difflib.unified_diff(original, candidate)))
    print("PASS: four terminal frames, six Rex calls and unchanged Git diff")
