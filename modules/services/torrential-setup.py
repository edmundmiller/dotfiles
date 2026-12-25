"""Run once as root on the NUC after activation. Never edit existing clients."""

import json
import sys
from http.client import HTTPConnection
from xml.etree import ElementTree

APPS = {
    'sonarr': (8989, 'v3', 'sonarr/.config/NzbDrone'),
    'radarr': (7878, 'v3', 'radarr/.config/Radarr'),
    'prowlarr': (9696, 'v1', 'prowlarr'),
}


def api(app, method, suffix='', body=None):
    port, version, folder = APPS[app]
    key = ElementTree.parse(f'/var/lib/{folder}/config.xml').findtext('ApiKey')
    conn = HTTPConnection('127.0.0.1', port, timeout=30)
    try:
        conn.request(method, f'/api/{version}/downloadclient{suffix}',
                     None if body is None else json.dumps(body),
                     {'X-Api-Key': key, 'Content-Type': 'application/json'})
        response = conn.getresponse()
        if not 200 <= response.status < 300:
            raise RuntimeError(f'{app} {method} {suffix}: HTTP {response.status}')
        data = response.read()
        return json.loads(data) if data else None
    finally:
        conn.close()


def setup(app):
    clients = api(app, 'GET')
    existing = next((c for c in clients if c['name'] == 'Torrential'), None)
    fields = dict(torrentFolder=f'/var/lib/torrential-arr/{app}',
                  saveMagnetFiles=True, magnetFileExtension='magnet')
    if app != 'prowlarr':
        fields.update(watchFolder=f'/data/media/downloads/complete/torrential/{app}', readOnly=False)
    if existing:
        client = existing
    else:
        client = next(c for c in api(app, 'GET', '/schema') if c['implementation'] == 'TorrentBlackhole')
        client.update(name='Torrential', enable=True, priority=50)
        for field in client['fields']:
            if field['name'] in fields:
                field['value'] = fields[field['name']]
    actual = {f['name']: f.get('value') for f in client['fields']}
    if (client['implementation'] != 'TorrentBlackhole' or not client['enable']
            or not fields.items() <= actual.items()):
        raise RuntimeError(f'{app}: unexpected schema or existing Torrential settings')
    for other in clients:
        if other['implementation'].lower() == 'qbittorrent' and other['enable']:
            if other['priority'] >= client['priority']:
                raise RuntimeError(f'{app}: cannot keep qBittorrent preferred')
            api(app, 'POST', '/test', other)
    api(app, 'POST', '/test', client)
    if not existing:
        client = api(app, 'POST', body=client)
        created.append((app, client['id']))
        api(app, 'POST', '/test', client)
    print(f"{app}: Torrential {client['id']} passed Test")


if __name__ == '__main__':
    created = []
    try:
        for name in sys.argv[1:]:
            setup(name)
    except Exception:
        for name, client_id in reversed(created):
            try:
                api(name, 'DELETE', f'/{client_id}')
            except Exception:
                print(f'{name}: rollback failed for client {client_id}', file=sys.stderr)
        raise
