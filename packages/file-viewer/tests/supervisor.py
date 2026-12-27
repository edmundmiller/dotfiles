"""Run the installed supervisor against a disposable raw-mode child."""

import os
import pty
import resource
import select
import signal
import subprocess
import sys
import termios

resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
for key, expected in [(b't', 101), (b'e', 101), (b'a', 128 + signal.SIGABRT),
                      (b'k', 128 + signal.SIGKILL), (b'q', 0)]:
    master, slave = pty.openpty()
    flags = termios.ECHO | termios.ICANON
    attrs = termios.tcgetattr(slave)
    attrs[3] |= flags
    attrs[6][termios.VERASE] = b'\x08'
    termios.tcsetattr(slave, termios.TCSANOW, attrs)
    before = termios.tcgetattr(slave)
    parent = subprocess.Popen([sys.argv[1]], stdin=slave, stdout=slave, stderr=slave)
    try:
        data = b''
        while b'\n' not in data:
            assert select.select([master], [], [], 5)[0], (key, parent.poll(), data)
            data += os.read(master, 4096)
        child = int(data.strip())
        assert child > 1 and child != parent.pid
        assert termios.tcgetattr(slave)[3] & flags == 0
        if key == b'k':
            os.kill(child, signal.SIGKILL)
        else:
            os.write(master, key)
        assert parent.wait(5) == expected, (key, parent.returncode)
        assert termios.tcgetattr(slave) == before, key
        if key == b't':
            assert select.select([master], [], [], 1)[0]
            assert b'bounds_check' in os.read(master, 8192)
    finally:
        if parent.poll() is None:
            parent.kill()
            parent.wait()
        os.close(master)
        os.close(slave)
