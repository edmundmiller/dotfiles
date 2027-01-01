"""Verify the completed cutover without changing providers, queues or progress."""

import json
import subprocess
from pathlib import Path

IMAGE = 'b3497115d38b453dcc74641b0b8281334cecdf8ac20d01a4de3aba35b24e8221'


async def repair(token):
    import asyncio
    import ipaddress
    import socket
    import time
    from types import SimpleNamespace
    from urllib.parse import urlencode, urlsplit
    from uuid import UUID

    import aiohttp
    from cryptography.fernet import Fernet
    from music_assistant.controllers.config.controller import ConfigController
    from music_assistant.helpers.audio import get_parts_from_position
    from music_assistant_models.streamdetails import MultiPartPath

    url = 'https://audiobookshelf.cinnamon-rooster.ts.net'
    book = '7b0ccf35-dbdd-4e82-9c2f-afefbe1a2f05'

    def accounts():
        data = json.loads(Path('/data/settings.json').read_text())
        ctx = SimpleNamespace(_fernet=Fernet(data['encryption_key'].encode()))
        result = {}
        for key, provider in data['providers'].items():
            if provider['domain'] != 'audiobookshelf' or not provider['enabled']:
                continue
            setup = {k: ConfigController.decrypt_string(ctx, v) if isinstance(v, str) else v
                     for k, v in provider['setup_data'].items()}
            result[key] = (provider['access'], setup)
        return result

    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as client, \
            client.ws_connect('ws://127.0.0.1:8095/ws', max_msg_size=16000000) as ws:
        async def mass(command, **args):
            key = str(time.monotonic_ns())
            await ws.send_json(dict(message_id=key, command=command, args=args))
            async with asyncio.timeout(20):
                while True:
                    msg = await ws.receive_json()
                    if msg.get('message_id') == key:
                        return msg['result']

        async def api(secret, path, body=None):
            headers = {'Authorization': 'Bearer ' + secret}
            async with client.request('GET' if body is None else 'POST', url + '/api/' + path,
                                      headers=headers, json=body, allow_redirects=False) as response:
                if response.status not in (200, 201, 204):
                    print('Audiobookshelf HTTP status', response.status, flush=True)
                    raise ValueError
                if not path.endswith('/close'):
                    return await response.json()

        await ws.receive_json(timeout=5)
        await mass('auth', token=token)
        user = await mass('auth/me')
        if user['username'] != 'emiller':
            raise ValueError
        print('Authenticated Music Assistant owner', flush=True)
        providers = accounts()
        (instance, (_, setup)), = [(k, v) for k, v in providers.items() if v[0]['owner'] == user['user_id']]
        other, = [v for k, v in providers.items() if k != instance]
        if (setup['url'] != url or setup['verify_ssl'] is not True
                or other[1]['url'].rstrip('/') != url
                or any(a['sharing'] != 'selected' or a['shared_users'] for a, _ in providers.values())):
            raise ValueError
        secret = setup['api_token']
        if ((await api(secret, 'me'))['username'] != 'emiller'
                or (await api(other[1]['api_token'], 'me'))['username'] != 'monimiller'):
            raise ValueError
        progress = 'me/progress/' + book
        before = await api(secret, progress)
        if before['libraryItemId'] != book or before['isFinished']:
            raise ValueError
        print('Verified both Lab accounts and read current bookmark', flush=True)
        print('Verified persisted service URL, TLS and account isolation', flush=True)
        item = await mass('music/item_by_uri', uri='library://audiobook/80')
        if not any(m['provider_instance'] == instance and m['item_id'] == book for m in item['provider_mappings']):
            raise ValueError
        print('Verified bedtime library mapping', flush=True)
        server = urlsplit((await mass('streams/info'))['base_url'])
        if server.scheme != 'http' or not server.port or server.username is not None:
            raise ValueError
        # Only pass the session ID to a local listener, even on a LAN-only bind.
        address = ipaddress.ip_address(server.hostname)
        with socket.socket(socket.AF_INET6 if address.version == 6 else socket.AF_INET) as check:
            check.bind((str(address), 0))
        print('Verified local Music Assistant stream address', flush=True)

        # Use a separate device slot, never a speaker or a live player queue.
        session = await api(secret, 'items/' + book + '/play', dict(
            deviceInfo=dict(deviceId='nuc-home-abs-check', clientName='Home check', clientVersion='1'),
            forceDirectPlay=True, forceTranscode=False, supportedMimeTypes=[], mediaPlayer='Home check'))
        sid = str(UUID(session['id']))
        print('Opened separate direct-play session', flush=True)
        try:
            parts = [MultiPartPath(path=str(i), duration=track['duration'])
                     for i, track in enumerate(session['audioTracks'])]
            print('Direct-play track count', len(parts), flush=True)
            remaining, offset = get_parts_from_position(parts, int(before['currentTime']))
            part = remaining[0]
            offset = min(offset, max(0, part.duration - 12))
            print('Selected bookmark track', flush=True)
            query = urlencode(dict(session_id=sid, part_id=part.path))
            stream = f'http://{server.netloc}/{instance}_part_stream?{query}'
            async with client.get(stream, headers={'Range': 'bytes=0-4095'}, allow_redirects=False) as response:
                print('Music Assistant stream HTTP status', response.status, flush=True)
                if response.status not in (200, 206) or not await response.content.read(4096):
                    raise ValueError
            result = subprocess.run(['ffmpeg', '-nostdin', '-xerror', '-v', 'error', '-ss', str(offset), '-i', stream,
                                     '-map', '0:a:0', '-t', '10', '-ar', '8000', '-ac', '1', '-f', 's16le', 'pipe:1'],
                                    stdout=subprocess.PIPE, timeout=35)
            print('Decoder exit and sample count', result.returncode, len(result.stdout) // 2, flush=True)
            if result.returncode or len(result.stdout) < 48000 or not any(result.stdout):
                raise ValueError
            print('Decoded non-silent audio through Music Assistant', flush=True)
        except Exception as error:
            print('Stream check failed:', type(error).__name__, flush=True)
            raise
        finally:
            # Empty close skips progress sync. Never submit a time or restore an old offset.
            await api(secret, 'session/' + sid + '/close', {})
            print('Closed direct-play session', flush=True)
            after = await api(secret, progress)
            if any(after[key] != before[key] for key in ('id', 'libraryItemId', 'currentTime', 'isFinished')):
                print('Lab bookmark changed during check', flush=True)
                raise ValueError
            print('Lab bookmark unchanged', flush=True)


if __name__ == '__main__':
    import inspect

    container, = json.loads(subprocess.check_output(['podman', 'inspect', 'music-assistant']))
    if container['Image'] != IMAGE or not container['State']['Running']:
        raise SystemExit('Unexpected Music Assistant container')
    entries = json.loads(Path('/var/lib/hass/.storage/core.config_entries').read_text())['data']['entries']
    entry, = [e for e in entries if e['domain'] == 'music_assistant' and not e.get('disabled_by')]
    code = ('import asyncio, json, subprocess, sys\nfrom pathlib import Path\n' + inspect.getsource(repair)
            + '\nasyncio.run(repair(sys.stdin.read()))')
    result = subprocess.run(['podman', 'exec', '-i', container['Id'], '/app/venv/bin/python', '-IBc', code],
                            input=entry['data']['token'].encode(), stderr=subprocess.DEVNULL, timeout=160)
    if result.returncode:
        raise SystemExit('Provider check failed; inspect the last verified stage before retrying')
