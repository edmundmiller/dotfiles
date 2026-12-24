# /// script
# dependencies = ["websockets>=15,<17"]
# ///
"""Read the Home button. Only the protected release passes --press."""

import json
from pathlib import Path
import sys
import time

from websockets.sync.client import connect


SWITCHES = (
    "switch.living_room_christmas_tree",
    "switch.white_icicles",
    "switch.christmas_tree_forest",
)
SCRIPT = "script.activate_christmas"


def read(socket, request_id, command, **fields):
    socket.send(json.dumps({"id": request_id, "type": command, **fields}))
    reply = json.loads(socket.recv(timeout=15))
    if reply.get("id") != request_id or not reply.get("success"):
        raise ValueError(f"Failed to read {command}")
    return reply["result"]


def inventory(states, dashboard):
    indexed = {s["entity_id"]: s for s in states}
    controls = {}
    for entity in (*SWITCHES, SCRIPT):
        state = indexed.get(entity, {})
        controls[entity] = {
            "state": state.get("state", "missing"),
            "name": state.get("attributes", {}).get("friendly_name"),
        }
    home = next(view for view in dashboard["views"] if view.get("path") == "home")
    buttons = [
        (section, card) for section in home["sections"] for card in section["cards"]
        if card.get("type") == "button" and card.get("name") == "Activate Christmas"
    ]
    expected = {
        "action": "perform-action",
        "perform_action": "script.turn_on",
        "target": {"entity_id": SCRIPT},
    }
    return {
        "controls": controls,
        "home_unrestricted": "visible" not in home,
        "home_button_count": len(buttons),
        "button_matches": len(buttons) == 1 and all(
            "visibility" not in section and "visibility" not in card
            and card.get("entity") == SCRIPT and card.get("tap_action") == expected
            for section, card in buttons
        ),
    }


def check_access(socket, states):
    user_id = next((s["attributes"].get("user_id") for s in states
                    if s["entity_id"] == "person.moni"), None)
    if not user_id:
        return "no linked user"
    try:
        users = read(socket, 4, "config/auth/list")
    except ValueError:
        return "user lookup unavailable"
    user = next((u for u in users if u["id"] == user_id), None)
    if not user or not user["is_active"]:
        return "missing or inactive"
    if "system-admin" in user["group_ids"]:
        return "admin"
    if "system-users" in user["group_ids"]:
        return "standard user"
    return "other permissions"


def press(socket, result, states, dashboard):
    if (not result["button_matches"] or not result["home_unrestricted"]
            or result["require_admin"] or not result["show_in_sidebar"]
            or result["controls"][SCRIPT]["state"] != "off"):
        raise ValueError("Shared Home button not ready")
    home = next(v for v in dashboard["views"] if v.get("path") == "home")
    tap = next(c["tap_action"] for section in home["sections"] for c in section["cards"]
               if c.get("type") == "button" and c.get("name") == "Activate Christmas")
    domain, service = tap["perform_action"].split(".")
    before = next(s for s in states if s["entity_id"] == SCRIPT)
    read(socket, 5, "call_service", domain=domain, service=service, target=tap["target"])
    for request_id in range(6, 36):
        time.sleep(1)
        after = {s["entity_id"]: s for s in read(socket, request_id, "get_states")}
        script = after[SCRIPT]
        triggered = script["attributes"].get("last_triggered")
        if (script["state"] == "off" and triggered and triggered != before["attributes"].get("last_triggered")
                and all(after[s]["state"] == "on" for s in SWITCHES)):
            print(json.dumps({"last_triggered": triggered, "after": {s: after[s]["state"] for s in SWITCHES}}))
            return
    raise ValueError("Could not confirm a fresh script run and all three switches on")


def main():
    with connect("ws://127.0.0.1:8123/api/websocket", open_timeout=10,
                 close_timeout=1, max_size=16 * 1024 * 1024, proxy=None) as socket:
        if json.loads(socket.recv(timeout=10))["type"] != "auth_required":
            raise ValueError("Unexpected handshake")
        token = Path("/run/agenix/ha-service-token").read_text().strip()
        socket.send(json.dumps({"type": "auth", "access_token": token}))
        if json.loads(socket.recv(timeout=10))["type"] != "auth_ok":
            raise ValueError("Authentication failed")
        states = read(socket, 1, "get_states")
        dashboard = read(socket, 2, "lovelace/config", url_path="nixos-lovelace")
        result = inventory(states, dashboard)
        dashboards = read(socket, 3, "lovelace/dashboards/list")
        home = next(d for d in dashboards if d["url_path"] == "nixos-lovelace")
        result["require_admin"] = home.get("require_admin", False)
        result["show_in_sidebar"] = home.get("show_in_sidebar")
        result["monica"] = check_access(socket, states)
        print(json.dumps(result, indent=2), flush=True)
        if sys.argv[1:] == ["--press"]:
            press(socket, result, states, dashboard)


if __name__ == "__main__":
    main()
