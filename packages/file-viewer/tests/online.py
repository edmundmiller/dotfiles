"""Exercise discovery, immutable documents, caching and cancellation offline."""

import json
import os
import pty
import select
import shutil
import subprocess
import sys
import tempfile
import termios
import time
from pathlib import Path


def run(marker):
    master, slave = pty.openpty()
    termios.tcsetwinsize(slave, (24, 110))
    child = subprocess.Popen([sys.argv[1]], cwd=root, env=env, stdin=slave, stdout=slave, stderr=slave)
    try:
        output = bytearray()
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline:
            if select.select([master], [], [], 0.1)[0]:
                output.extend(os.read(master, 65536))
            elif marker in output:
                break
        assert marker in output and b'\033]52;' not in output, (output[-300:], child.poll())
        os.write(master, b'q')
        assert child.wait(2) == 0
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()
        os.close(master)
        os.close(slave)


with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp).resolve()
    root = home / 'repo'
    subprocess.run(['git', 'init', '-q', root], check=True)
    (root / 'sample').write_text('ready_marker')
    config = home / '.config/file-viewer/config.toml'
    config.parent.mkdir(parents=True)
    log = home / 'calls'
    cache = home / '.cache/file-viewer/update-check.json'
    env = dict(HOME=str(home), PATH=f"{home}:{os.environ['PATH']}", FILE_VIEWER_NO_UPDATE_CHECK='1')
    git = home / 'git'
    git.write_text(f'''#!/bin/sh
if [ "$1" != ls-remote ]; then exec {shutil.which('git')} "$@"; fi
test "$PWD:$GIT_ALLOW_PROTOCOL:$GIT_TERMINAL_PROMPT" = /:https:0 || exit 1
echo "$*" >> '{log}'
printf '%s\\t%s\\n' {'a'*40} HEAD {'b'*40} refs/tags/v2.10.0 {'c'*40} 'refs/tags/v2.10.0^{{}}' {'d'*40} refs/tags/v2.9.0 {'e'*40} refs/tags/v3.0.0-beta
''')
    curl = home / 'curl'
    curl.write_text(f'''#!/bin/sh
for url do :; done
echo "$url" >> '{log}'
case "$url" in
  */{'c'*40}/CHANGELOG.md) printf '## [2.0.0]\\nold\\n## [2.9.0]\\nprior\\n## [2.10.0] - today\\nlatest\\n200';;
  */{'a'*40}/project-spotlight.md) printf '# New project\\033]52;c;unsafe\\007\\nBody\\n200';;
  *) exit 1;;
esac
''')
    git.chmod(0o700)
    curl.chmod(0o700)
    run(b'ready_marker')
    assert not log.exists()
    config.write_text('update_check = true\n')
    run(b'Spotlight: New project')
    record = json.loads(cache.read_text())
    assert record['latest_seen'] == '2.10.0'
    assert record['release_details']['details'] == '## [2.10.0] - today\nlatest\n## [2.9.0]\nprior\n'
    run(b'Spotlight: New project')
    assert log.read_text().splitlines() == [
        'ls-remote https://github.com/smarzban/file-viewer HEAD refs/tags/v*',
        f"https://raw.githubusercontent.com/smarzban/file-viewer/{'c'*40}/CHANGELOG.md",
        f"https://raw.githubusercontent.com/smarzban/file-viewer/{'a'*40}/project-spotlight.md",
    ]
    record['last_check_unix'] = 0
    cache.write_text(json.dumps(record))
    git.write_text(f'''#!/bin/sh
if [ "$1" != ls-remote ]; then exec {shutil.which('git')} "$@"; fi
echo hanging >> '{log}'
exec sleep 30
''')
    run(b'Spotlight: New project')
    assert log.read_text().endswith('hanging\n') and json.loads(cache.read_text()) == record
