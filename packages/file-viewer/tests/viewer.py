"""Exercise the native worker, including terminal and host cleanup."""

import os
import pty
import select
import subprocess
import sys
import tempfile
import termios
import time
from pathlib import Path


def frame(fd, marker):
    output = bytearray()
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        if select.select([fd], [], [], 0.1)[0]:
            output.extend(os.read(fd, 65536))
        elif marker in output:
            return output
    raise AssertionError((marker, output[-400:]))


with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp).resolve()
    root = home / 'work tree'
    subprocess.run(['git', 'init', '-q', root], check=True)
    (root / '.git/info/exclude').write_text('ignored.txt\n')
    (root / 'ignored.txt').write_text('not for display')
    (root / 'visible.txt').write_text('visible_marker\n\033]52;c;unsafe\007')
    rex = home / 'rex'
    rex.write_text('#!/bin/sh\nprintf "%s\\n" "$@" >> "$HOME/calls"\n')
    rex.chmod(0o700)
    env = dict(HOME=str(home), PATH=os.environ['PATH'], REX_BIN=str(rex), FILE_VIEWER_NO_UPDATE_CHECK='1',
               REX_BLOCK='block:self', FILE_VIEWER_REX_ANCHOR='block:other')
    master, slave = pty.openpty()
    termios.tcsetwinsize(slave, (24, 110))
    before = termios.tcgetattr(slave)
    try:
        for args in [[], ['--pick-root']]:
            child = subprocess.Popen([sys.argv[1], *args], stdin=slave, stdout=slave,
                                     stderr=slave, cwd=root, env=env)
            try:
                if not args:
                    initial = frame(master, b'visible_marker')
                    assert b'ignored.txt' not in initial and b'\033]52;' not in initial
                    os.write(master, b'Z')
                    frame(master, b'visible_marker')
                    os.write(master, b'qi')
                    frame(master, b'ignored.txt')
                    os.write(master, b'q')
                else:
                    frame(master, b'Open file viewer')
                    os.write(master, b'work tree/visible.txt\r')
                assert child.wait(8) == 0
                assert termios.tcgetattr(slave) == before
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait()
        config = home / '.config/file-viewer/config.toml'
        config.parent.mkdir(parents=True)
        config.write_text('''tree_position = "right"
tree_width = 40
tree_max_cols = 60
hide_dotfiles = true
scroll_lines = 2
syntax = "cat"
open_direction = 'down'
[keys]
nav_down = ["F2", # multiline
            "g",]
close = "Q"
''')
        assert subprocess.check_output([sys.argv[1], '--open-direction'], env=env).strip() == b'down'
        (root / '.secret').write_text('hidden')
        (root / 'z.txt').write_text('first line\nsecond line\nthird line\n' + 'more\n' * 40)
        child = subprocess.Popen([sys.argv[1]], stdin=slave, stdout=slave, stderr=slave, cwd=root, env=env)
        try:
            initial = frame(master, b'visible_marker')
            assert b'\033[1;67H' in initial and b'.secret' not in initial and b'\033[?1006h' in initial
            os.write(master, b'jq')  # both defaults were replaced
            frame(master, b'visible_marker')
            os.write(master, b'\033OQ')
            frame(master, b'first line')
            os.write(master, b'\033[<65;20;3M')
            assert b'second line' not in frame(master, b'third line')
            os.write(master, b'\033[<0;3;2M\033[<32;7;2M\033[<0;7;2m')
            assert b'\033[7mthird\033[27m' in frame(master, b'\033]52;c;dGhpcmQ=\007')
            os.write(master, b'\033[<0;67;4M\033[<32;56;4M\033[<0;56;4m')
            frame(master, b'\033[1;56H')
            os.write(master, b'\033[<0;75;2M\033[<0;75;2m')
            frame(master, b'visible_marker')
            os.write(master, b'\033[<0;75;2M\033[<0;75;2m')
            assert b'z.txt' not in frame(master, b'visible_marker')
            os.write(master, b'QQ')
            assert child.wait(8) == 0
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
        config.write_text('open_direction = "down"\n[keys]\nrefresh = 42\n')
        assert subprocess.check_output([sys.argv[1], '--open-direction'], env=env).strip() == b'right'
    finally:
        os.close(master)
        os.close(slave)
    calls = (home / 'calls').read_text().splitlines()
    assert calls == [
        '--autostart=false', 'zoom', '--on', '--autostart=false', 'zoom', '--off',
        '--autostart=false', 'split', '--shell=none', '--split', 'right', '-b',
        'block:other', '--cwd', str(home), '--label', 'Files', '--env',
        f'FILE_VIEWER_ROOT={root}', '--env', f'FILE_VIEWER_OPEN={root}/visible.txt',
        '--', str(Path(sys.argv[1]).resolve()),
    ], calls
