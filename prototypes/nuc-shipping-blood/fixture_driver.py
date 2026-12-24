#!/usr/bin/env python3
"""Run Blood shipping turns with a disposable receipt and a recorded transport."""

import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from repair_poll_fixture import poll_fixture_child


FIXTURE_BINARY = Path(__file__).resolve().parent / "build/nuc-shipping-fixture"


def sync_fixture_receipt(path, receipt):
    """Replace the receipt atomically and sync both file data and directory entry."""
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as output:
            json.dump(receipt, output, indent=2, sort_keys=True)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(temporary).unlink(missing_ok=True)


def blood_fixture_turn(mode, document):
    result = subprocess.run(
        [FIXTURE_BINARY, mode], input=json.dumps(document), text=True,
        # Service admission can make three parse-only calls, each with a 10 s cap.
        capture_output=True, timeout=35, check=False, env={"PATH": os.environ.get("PATH", os.defpath)},
    )
    if result.returncode:
        raise ValueError(result.stderr.strip() or "NUC fixture decision process failed")
    return json.loads(result.stdout)


class RecordedTransport:
    """Only consumes fixture data and appends a local trace; never invokes gh."""

    def __init__(self, root, responses):
        self.root = root
        self.responses = responses
        self.now = 0

    def claim_time(self):
        return self.responses["clock"]

    def call(self, method, endpoint, payload=None):
        key = ("dispatch" if method == "POST" else "actor" if endpoint == "user" else
               "main" if endpoint.endswith("/git/ref/heads/main") else "pages")
        item = {"method": method, "endpoint": endpoint}
        latency = self.responses.get("latency", {})
        seconds = latency.get(key, 0)
        if type(seconds) is not int or seconds < 0:
            raise ValueError("Invalid shipping fixture latency")
        if latency:
            item.update(at=self.now, budget=30)
        if payload is not None:
            item["payload"] = payload
        with (self.root / "transport.jsonl").open("a") as output:
            print(json.dumps(item), file=output, flush=True)
            os.fsync(output.fileno())
        self.now += min(seconds, 30)
        if seconds >= 30:
            if method == "POST":
                raise ValueError("Dispatch outcome unknown; do not replay or race recovery")
            raise ValueError(f"Fixture {key} read timed out")
        if method == "POST":
            state = self.responses.get("dispatch", "accepted")
            if state == "exit-after-send":
                os._exit(72)  # Only a disposable fixture runner uses this crash point.
            if state != "accepted":
                raise ValueError("Dispatch outcome unknown; do not replay or race recovery")
            return None
        if key not in self.responses:
            raise ValueError(f"Fixture {key} read failed")
        return self.responses[key]


def run_shipping_fixture(root, command, request, transport):
    """Serialize one delivery; apply each Blood patch before its next effect."""
    return run_shipping_receipt(root / "receipt.json", command, request, transport)


def run_shipping_receipt(path, command, request, transport):
    """Drive Blood against an existing receipt and an injected transport."""
    try:
        if command not in {"request", "reconcile"}:
            raise ValueError("Unknown NUC shipping fixture command")
        with path.with_suffix(path.suffix + ".shipping-lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            receipt = json.loads(path.read_text())

            def turn(name, **evidence):
                response = blood_fixture_turn("shipping-fixture", {
                    "turn": name, "active": receipt.get("schemaVersion") == 2 and receipt.get("status") == "active",
                    "full": receipt.get("authority", {}).get("mode") == "full",
                    "prior": receipt.get("nucShipping") or {}, "request": request, **evidence,
                })
                if response["error"]:
                    raise ValueError(response["error"])
                patch = json.loads(response["patch"])
                if patch:
                    if not receipt.get("nucShipping"):
                        receipt["nucShipping"] = {}
                    receipt["nucShipping"].update(patch)
                    sync_fixture_receipt(path, receipt)
                return response

            response = turn(command)
            if response["action"] == "preflight":
                actor = transport.call("GET", response["lookup"])
                response = turn("identify", actor=actor)
                main = transport.call("GET", response["lookup"])
                response = turn("claim", actor=actor, main=main, clock=transport.claim_time())
                if response["action"] != "sync_claim_then_dispatch_fixture":
                    raise ValueError("NUC fixture claim did not authorize a dispatch")
                # The only writer follows the fresh durable claim, and has no retry path.
                transport.call("POST", response["lookup"], json.loads(response["payload"]))
                response = turn("accepted")
            if response["action"] == "reconcile":
                response = turn("reconcile")
            if response["action"] == "list":
                response = turn("listed", pages=transport.call("GET", response["lookup"]))
            if response["action"] != "done":
                raise ValueError("Invalid final NUC fixture action")
            return 0, receipt["nucShipping"], ""
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as error:
        return 1, None, f"NUC shipping stopped: {error}"


def run_repair_release_fixture(root, fixture):
    """Claim each fake release effect in a durable journal before recording it."""
    path = root / "repair-journal.json"
    results = []
    with (root / "repair-journal.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not path.exists():
            admission = blood_fixture_turn("release-fixture", fixture["admission"])
            if admission["diagnostic"]:
                return {"diagnostic": admission["diagnostic"], "writes": []}
            sync_fixture_receipt(path, admission["journal"])
        for event in fixture["events"]:
            journal = json.loads(path.read_text())
            poll = None
            clock_path = root / "repair-clock.json"
            if event["event"] in {"Poll", "ReconcileHost"}:
                event, poll = poll_fixture_child(journal, event, clock_path, blood_fixture_turn, sync_fixture_receipt)
                if event is None:
                    results.append({"phase": journal["phase"], "write": "NoWrite", "diagnostic": poll["diagnostic"], "poll": poll})
                    continue
            if event["event"] == "DispatchAccepted" and "accepted_at" in event and clock_path.exists():
                if event["accepted_at"] < json.loads(clock_path.read_text())["now"]:
                    results.append({"phase": journal["phase"], "write": "NoWrite", "diagnostic": "Host poll clock moved backwards; do not race recovery"})
                    continue
            response = blood_fixture_turn("release-fixture", event | {"journal": journal})
            if poll is not None:
                response["poll"] = poll
            results.append(response)
            if response["diagnostic"]:
                continue
            journal.update({key: response[key] for key in ("phase", "repair", "child_run_id", "child_started_at")})
            sync_fixture_receipt(path, journal)
            if response["write"] != "NoWrite":
                operation = {key: response[key] for key in ("write", "expected_sha", "path", "source")}
                if response["operation"]:
                    operation["payload"] = {"ref": "main", "return_run_details": True, "inputs": {
                        "operation": response["operation"], "expected_sha": response["expected_sha"],
                    }}
                with (root / "repair-writes.jsonl").open("a") as output:
                    print(json.dumps(operation), file=output, flush=True)
                    os.fsync(output.fileno())
    trace = root / "repair-writes.jsonl"
    return {"results": results, "journal": json.loads(path.read_text()),
            "writes": [json.loads(line) for line in trace.read_text().splitlines()] if trace.exists() else []}


def main():
    fixture = json.load(sys.stdin)
    # Never accept a caller's receipt path. Every run gets its own throwaway root.
    build = FIXTURE_BINARY.parent
    with tempfile.TemporaryDirectory(prefix="nuc-fixture-", dir=build) as temporary:
        root = Path(temporary)
        if "repair" in fixture:
            print(json.dumps(run_repair_release_fixture(root, fixture["repair"]), indent=2))
            return
        sync_fixture_receipt(root / "receipt.json", fixture["receipt"])
        results = []
        for delivery in fixture["deliveries"]:
            responses = delivery.get("responses", {})
            if responses.get("dispatch") == "exit-after-send":
                raise ValueError("Use the disposable crash test for exit-after-send")
            results.append(run_shipping_fixture(root, delivery["command"], delivery.get("request", {}),
                                                RecordedTransport(root, responses)))
        trace = root / "transport.jsonl"
        json.dump({"results": results, "receipt": json.loads((root / "receipt.json").read_text()),
                   "transport": [json.loads(line) for line in trace.read_text().splitlines()] if trace.exists() else []},
                  sys.stdout, indent=2)
        print()


if __name__ == "__main__":
    main()
