"""Test before switching only the managed Torrential clients, restoring them on failure."""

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


def setup(app, undo):
    clients = api(app, 'GET')
    existing = next((c for c in clients if c['name'] == 'Torrential'), None)
    fields = dict(torrentFolder=f'/var/lib/torrential-arr/{app}',
                  saveMagnetFiles=True, magnetFileExtension='magnet')
    if app != 'prowlarr':
        fields.update(watchFolder=f'/data/media/downloads/complete/torrential/{app}', readOnly=False)
    implementation = 'TorrentBlackhole' if app == 'prowlarr' else 'Transmission'
    migrate = existing and existing['implementation'] == 'TorrentBlackhole' and app != 'prowlarr'
    if migrate:
        old = {f['name']: f.get('value') for f in existing['fields']}
        if not fields.items() <= old.items() or not existing['enable'] or existing['tags']:
            raise RuntimeError(f'{app}: refusing to replace custom Blackhole settings')
    if app != 'prowlarr':
        category = 'tvCategory' if app == 'sonarr' else 'movieCategory'
        fields = {'host': '127.0.0.1', 'port': 47920, 'urlBase': f'/{app}/', category: app, 'addPaused': False}
    if existing and not migrate:
        client = existing
    else:
        client = next(c for c in api(app, 'GET', '/schema') if c['implementation'] == implementation)
        client.update(name='Torrential', enable=True, priority=50)
        if migrate:
            client['id'] = existing['id']
        for field in client['fields']:
            if field['name'] in fields:
                field['value'] = fields[field['name']]
    actual = {f['name']: f.get('value') for f in client['fields']}
    if (client['implementation'] != implementation or not client['enable'] or client['priority'] != 50
            or (app != 'prowlarr' and not client['removeCompletedDownloads'])
            or not fields.items() <= actual.items()):
        raise RuntimeError(f'{app}: unexpected schema or existing Torrential settings')
    if app != 'prowlarr':
        preferred = next(c for c in clients if c['implementation'].lower() == 'qbittorrent'
                         and c['enable'] and c['priority'] == 1)
        api(app, 'POST', '/test', preferred)
    api(app, 'POST', '/test', client)
    if migrate:
        undo.append((app, existing['id'], existing))
        client = api(app, 'PUT', f"/{existing['id']}", client)
    elif not existing:
        client = api(app, 'POST', body=client)
        undo.append((app, client['id'], None))
    if migrate or not existing:
        client = api(app, 'GET', f"/{client['id']}")
        if client['implementation'] != implementation:
            raise RuntimeError(f'{app}: client replacement failed')
        api(app, 'POST', '/test', client)
    print(f"{app}: Torrential {client['id']} passed Test")


if __name__ == '__main__':
    undo = []
    try:
        for name in sys.argv[1:]:
            setup(name, undo)
    except Exception:
        for name, client_id, original in reversed(undo):
            try:
                api(name, 'PUT' if original else 'DELETE', f'/{client_id}', original)
            except Exception:
                print(f'{name}: rollback failed for client {client_id}', file=sys.stderr)
        raise
