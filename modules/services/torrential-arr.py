"""Drain Torrent Blackhole drops through Torrential 0.9's local engine."""

import json
import sys
import time
from http.client import HTTPConnection, HTTPException
from pathlib import Path

INBOX = Path('/var/lib/torrential-arr')
DOWNLOADS = Path('/data/media/downloads')
TOKEN = Path('/var/lib/torrential/state/engine-token')


def engine(op, **fields):
    # Local framed RPC keeps magnets off argv and never spawns a second engine.
    access = json.loads(TOKEN.read_bytes())
    conn = HTTPConnection('127.0.0.1', access['port'], timeout=80)
    try:
        conn.request('POST', '/engine?version=0.9.0&wire=12', json.dumps(dict(op=op, **fields)), {
            'Content-Type': 'application/json',
            'Authorization': 'Bearer ' + access['token'],
        })
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError('engine unavailable')
        size = int.from_bytes(response.read(4), 'big')
        result = json.loads(response.read(size))
        if result['type'] == 'error':
            raise RuntimeError('engine rejected request')
        return result
    finally:
        conn.close()


def scan(app):
    pending = INBOX / ('pending-' + app)
    pending.mkdir(mode=0o700, exist_ok=True)
    watch = DOWNLOADS / 'complete' / 'torrential' / app
    watch.mkdir(parents=True, exist_ok=True)
    for drop in (INBOX / app).iterdir():
        if drop.suffix not in ('.torrent', '.magnet') or drop.stem in ('.', '..'):
            continue
        if drop.is_symlink() or not drop.is_file() or time.time() - drop.stat().st_mtime < 5:
            continue
        if not (pending / drop.name).exists():
            drop.rename(pending / drop.name)

    for request in pending.iterdir():
        if request.is_symlink() or not request.is_file():
            continue
        record = request.with_suffix('.job')
        stage = DOWNLOADS / 'incomplete' / 'torrential' / app / record.name
        final = watch / request.stem
        try:
            if final.is_symlink() or stage.is_symlink():
                raise RuntimeError('destination occupied')
            # Match by private staging directory across restarts. A duplicate
            # already running in the player keeps its own directory.
            if request == record:
                jobs = engine('status', refs=[])['jobs']
                job = next((j for j in jobs if j['dir'] == str(stage)), None)
                if job is None:
                    raise RuntimeError('missing job')
            else:
                if record.exists() or final.exists():
                    raise RuntimeError('destination occupied')
                if request.suffix == '.magnet':
                    target = dict(kind='magnet', value=request.read_text(encoding='utf-8-sig').strip())
                else:
                    target = dict(kind='torrent_file', value=str(request))
                args = dict(target=target, dir=str(stage), files=[], max_size=None)
                job = engine('get', dry_run=False, **args)['reply']['job']
                if job['dir'] != str(stage):
                    raise RuntimeError('duplicate')
                request.rename(record)
                request = record
            if job['state'] == 'error':
                raise RuntimeError('check job in Torrential')
            if job['state'] != 'done':
                continue
            if stage.exists():
                if final.exists():
                    raise RuntimeError('destination occupied')
                stage.rename(final)
            engine('remove', refs=[job['id']], delete=False)
            request.unlink()
        except (OSError, HTTPException, ValueError, RuntimeError, KeyError, IndexError) as exc:
            print(f'{app}: retained {request.name!r} ({type(exc).__name__})', file=sys.stderr)


if __name__ == '__main__':
    for name in sys.argv[1:]:
        scan(name)
