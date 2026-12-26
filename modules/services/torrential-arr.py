"""Serve Arr's Transmission requests or drain Blackhole drops through Torrential 0.9."""

import base64
import json
import secrets
import socketserver
import sys
import tempfile
import time
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler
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


ROOT = DOWNLOADS / 'complete' / 'torrential' / 'rpc'
SOCKET = INBOX / 'transmission.sock'
SESSION = secrets.token_hex(24)
SESSION_HEADER = 'X-Transmission-Session-Id'


def torrent(job, app):
    progress = job['progress']
    size = progress['size'] or 0
    state = job['state']
    done = state == 'done'
    # Torrential drops its libtorrent handle at completion. Only then may
    # Arr move files and remove the stopped job (zero seed ratio target).
    status = {'queued': 3, 'metadata': 4, 'checking': 2, 'downloading': 4,
              'paused': 0, 'error': 0, 'done': 0}[state]
    return dict(hashString=job['id'], name=job['name'] or job['id'],
                downloadDir=job['dir'], labels=[app], status=status,
                totalSize=size, leftUntilDone=max(0, size - progress['verified']),
                rateDownload=progress['down_rate'], rateUpload=progress['up_rate'],
                eta=progress['eta'] if progress['eta'] is not None else -1,
                isFinished=done, seedRatioMode=1 if done else 2, seedRatioLimit=0,
                seedIdleMode=2, secondsSeeding=0,
                errorString='Check download in Torrential' if state == 'error' else '')


def rpc(app, method, args):
    folder = ROOT / app
    if method == 'session-get':
        return {'version': '4.0.0 (Torrential adapter)', 'rpc-version': 17, 'download-dir': str(ROOT)}
    if method == 'torrent-add':
        # Arr sends both the category label and session download-dir/category.
        if args.get('paused') or args.get('labels') != [app] or args.get('download-dir') != str(folder):
            raise ValueError('unsupported destination or paused add')
        with tempfile.TemporaryDirectory(dir=INBOX) as tmp:
            if 'metainfo' in args:
                path = Path(tmp) / 'input.torrent'
                path.write_bytes(base64.b64decode(args['metainfo'], validate=True))
                target = dict(kind='torrent_file', value=str(path))
            elif args['filename'].startswith('magnet:?'):
                target = dict(kind='magnet', value=args['filename'])
            else:
                raise ValueError('expected magnet or torrent')
            dest = folder / secrets.token_hex(16)
            job = engine('get', target=target, dir=str(dest), files=[], max_size=None, dry_run=False)['reply']['job']
            if Path(job['dir']).parent != folder:
                raise ValueError('torrent belongs to another client')
            key = 'torrent-added' if job['dir'] == str(dest) else 'torrent-duplicate'
            return {key: torrent(job, app)}

    ids = {value.lower() for value in args.get('ids', [])}
    jobs = [job for job in engine('status', refs=[])['jobs']
            if Path(job['dir']).parent == folder and (not ids or job['id'] in ids)]
    if method == 'torrent-get':
        return {'torrents': [torrent(job, app) for job in jobs]}
    if method == 'torrent-remove' and ids:
        for job in jobs:
            engine('remove', refs=[job['id']], delete=args.get('delete-local-data') is True)
            try:
                Path(job['dir']).rmdir()
            except OSError:
                # Files retained by request or still being removed by the engine.
                pass
        return {}
    if method == 'torrent-set' and ids and args.keys() <= {
            'ids', 'seedRatioMode', 'seedRatioLimit', 'seedIdleMode', 'seedIdleLimit'}:
        # Arr sends indexer limits after adding. Torrential never seeds.
        return {}
    raise ValueError('unsupported request')


class Transmission(BaseHTTPRequestHandler):
    timeout = 30

    def address_string(self):
        return 'local'

    def do_GET(self):
        self.send_response(409)
        self.send_header(SESSION_HEADER, SESSION)
        self.end_headers()

    def do_POST(self):
        if self.headers.get(SESSION_HEADER) != SESSION:
            return self.do_GET()
        app = self.path.split('/')[1]
        if app not in ('sonarr', 'radarr') or self.path != f'/{app}/rpc':
            return self.send_error(404)
        try:
            size = int(self.headers['Content-Length'])
            if not 0 < size <= 32 * 1024 * 1024:
                return self.send_error(413)
            request = json.loads(self.rfile.read(size))
            result = rpc(app, request['method'], request.get('arguments') or {})
            response = dict(result='success', arguments=result, tag=request.get('tag'))
        except (OSError, HTTPException, RuntimeError, ValueError, KeyError, TypeError, AttributeError) as exc:
            self.log_error('RPC failed: %s', type(exc).__name__)
            response = dict(result='Torrential request failed', arguments={})
        data = json.dumps(response).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == '__main__':
    if sys.argv[1:] == ['serve']:
        for app in ('sonarr', 'radarr'):
            (ROOT / app).mkdir(parents=True, exist_ok=True)
        SOCKET.unlink(missing_ok=True)
        with socketserver.ThreadingUnixStreamServer(str(SOCKET), Transmission) as server:
            SOCKET.chmod(0o600)
            server.serve_forever()
    else:
        for name in sys.argv[1:]:
            scan(name)
