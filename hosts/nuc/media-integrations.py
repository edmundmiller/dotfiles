"""Bootstrap missing config entries without replacing HA-managed identities or options."""

import json
import os
import sys
from http.client import HTTPConnection
from pathlib import Path
from xml.etree import ElementTree

credentials = Path(os.environ["CREDENTIALS_DIRECTORY"])


def api(path, data=None):
    conn = HTTPConnection("127.0.0.1", 8123, timeout=30)
    try:
        conn.request(
            "GET" if data is None else "POST",
            f"/api/config/config_entries/{path}",
            None if data is None else json.dumps(data),
            {
                "Authorization": "Bearer " + (credentials / "token").read_text().strip(),
                "Content-Type": "application/json",
            },
        )
        response = conn.getresponse()
        if response.status != 200:
            raise SystemExit(f"Home Assistant config entries: HTTP {response.status}")
        return json.load(response)
    finally:
        conn.close()


existing = {entry["domain"] for entry in api("entry")}
for domain, url in json.loads(Path(sys.argv[1]).read_text()).items():
    if domain in existing:
        continue

    data = {"url": url}
    if domain == "qbittorrent":
        login = json.loads((credentials / domain).read_text())
        data.update(username=login["username"], password=login["password"], verify_ssl=True)
    elif domain in ("sonarr", "radarr"):
        key = ElementTree.parse(credentials / domain).findtext("ApiKey")
        if not key:
            raise SystemExit(f"{domain}: missing API key")
        data["api_key"] = key
        if domain == "sonarr":
            data["more_options"] = {"verify_ssl": True}
        else:
            data["verify_ssl"] = True

    flow = api("flow", {"handler": domain})
    if flow.get("step_id") != "user":
        raise SystemExit(f"{domain}: unexpected setup step")
    result = api("flow/" + flow["flow_id"], data)
    if result["type"] != "create_entry":
        raise SystemExit(f"{domain}: Home Assistant did not accept the configuration")
    print(f"Created {domain} config entry")
