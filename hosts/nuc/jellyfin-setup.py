"""One-time post-migration tasks. Never send credentials outside loopback."""

import json
import secrets
import sqlite3
import sys
from datetime import datetime, timezone
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


http = build_opener(ProxyHandler({}), NoRedirect())


def api(path, token=None, body=None):
    auth = 'MediaBrowser Client="NUC setup", Device="NUC", DeviceId="nuc-jellyfin-setup", Version="1"'
    if token:
        auth += f', Token="{token}"'
    request = Request(
        'http://127.0.0.1:8096' + path,
        data=None if body is None else json.dumps(body).encode(),
        headers={'Authorization': auth, 'Content-Type': 'application/json'},
    )
    with http.open(request, timeout=30) as response:
        return json.loads(response.read() or b'null')


def provision(token, password):
    folders = api('/Library/VirtualFolders', token)
    roots = {'/data/media/video/movies', '/data/media/video/shows'}
    ids = {f['ItemId'] for f in folders if set(f['Locations']) & roots}
    if len(ids) != 2 or not roots.issubset({p for f in folders for p in f['Locations']}):
        raise RuntimeError('Expected both NAS libraries')
    users = api('/Users', token)
    if not any(u['Name'] == 'emiller' and u['Policy']['IsAdministrator'] for u in users):
        raise RuntimeError('Unexpected administrator')
    user = next((u for u in users if u['Name'].casefold() == 'monimiller'), None)
    if user is None:
        user = api('/Users/New', token, {'Name': 'monimiller', 'Password': password})
        policy = user['Policy']
        policy.update(IsAdministrator=False, EnableAllFolders=False, EnabledFolders=sorted(ids))
        api('/Users/' + user['Id'] + '/Policy', token, policy)
    if user['Policy']['IsAdministrator']:
        raise RuntimeError('Refusing to change an administrator')
    session = api('/Users/AuthenticateByName', body={'Username': 'monimiller', 'Pw': password})
    try:
        account = session['User']
        views = api('/UserViews', session['AccessToken'])['Items']
        if (account['Id'] != user['Id'] or account['Policy']['IsAdministrator']
                or not ids.issubset({v['Id'] for v in views})):
            raise RuntimeError('Account or library verification failed')
    finally:
        api('/Sessions/Logout', session['AccessToken'], {})


def main():
    name = 'NUC Jellyfin 12 migration'
    db = sqlite3.connect('file:data/jellyfin.db?mode=rw', uri=True, timeout=30)
    # Same key record as Jellyfin's AuthenticationManager. The secret lives
    # only in the private server DB and process memory for this operation.
    token = secrets.token_hex(16)
    now = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
    with db:
        db.execute('DELETE FROM ApiKeys WHERE Name = ?', (name,))
        if sys.argv[1:] == ['cleanup']:
            return
        db.execute('INSERT INTO ApiKeys (Name, AccessToken, DateCreated, DateLastActivity) '
                   'VALUES (?, ?, ?, ?)', (name, token, now, now))
    try:
        api('/Library/Refresh', token, {})
        password = sys.stdin.read().rstrip('\n')
        if len(password) < 24:
            raise RuntimeError('Missing generated password')
        provision(token, password)
    finally:
        with db:
            db.execute('DELETE FROM ApiKeys WHERE Name = ? AND AccessToken = ?', (name, token))
        try:
            api('/Users', token)
        except HTTPError as error:
            if error.code != 401:
                raise
        else:
            raise RuntimeError('Temporary key still accepted')


if __name__ == '__main__':
    main()
