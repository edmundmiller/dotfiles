"""A one-delivery-at-a-time fake Incident Pi transport with virtual time."""

import fcntl
import json
import os

from fixture_driver import blood_fixture_turn, sync_fixture_receipt


def run_notice_fixture(root, payload, responses, now=0):
    """Record one fake send per claim, retrying only a proven unclaimed refusal."""
    path = root / "notice.json"
    trace_file = root / "notices.jsonl"
    trace = []
    if type(now) is not int or not 0 <= now <= 1_000_000_000:
        raise ValueError("Invalid fixture clock")
    scripted = iter(responses)
    with (root / "notice.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = json.loads(path.read_text()) if path.exists() else {
            "payload": payload, "phase": "ready", "attempt": 0, "next_at": now,
        }
        if state["payload"] != payload or state["phase"] == "unknown":
            raise ValueError("Repair notice outcome unknown or refused; do not replay")
        if state["phase"] == "accepted":
            return state["body"], trace
        while state["phase"] in {"ready", "unclaimed"}:
            now = max(now, state["next_at"])
            state["phase"] = "unknown"
            sync_fixture_receipt(path, state)
            row = {"notice": payload["action"], "attempt": state["attempt"], "at": now}
            trace.append(row)
            with trace_file.open("a") as output:
                print(json.dumps(row), file=output, flush=True)
                os.fsync(output.fileno())
            response = next(scripted, {})
            seconds = response.get("seconds", 0)
            if type(seconds) is not int or seconds < 0 or seconds >= 115 or response.get("error"):
                raise ValueError("Repair notice outcome unknown or refused; do not replay")
            now += seconds
            headers = response.get("headers", {})
            status = response.get("status", 0)
            decision = blood_fixture_turn("repair-fixture", {
                "command": "notice-result", "action": payload["action"], "retry": state["attempt"], "http": status,
                "after": headers.get("Retry-After", ""), "admission": headers.get("x-incident-pi-admission", ""),
            })
            if decision["action"] == "accepted":
                body = response.get("body")
                if payload["action"] != "escalate" and (not isinstance(body, dict) or len(json.dumps(body).encode()) > 64_001):
                    raise ValueError("Repair notice reply missing or invalid; do not replay")
                state.update(phase="accepted", body=body)
                sync_fixture_receipt(path, state)
                return body, trace
            if decision["action"] != "wait-15-seconds":
                raise ValueError(decision["diagnostic"])
            state.update(phase="unclaimed", attempt=state["attempt"] + 1, next_at=now + 15)
            sync_fixture_receipt(path, state)
        raise ValueError("Invalid repair notice journal state")
