"""Interpret Blood's read-only host decisions against a disposable scripted clock."""

import json


class ScriptedHostReads:
    """Virtual seconds, with no sleep or network access."""

    def __init__(self, clock, reads):
        if type(clock) is not int or not 0 <= clock <= 1_000_000_000:
            raise ValueError("Invalid fixture clock")
        self.now = clock
        self.reads = iter(reads)
        self.trace = []

    def read(self, decision):
        frame = next(self.reads, {})
        kind = decision["action"]
        budget = decision["read_budget"]
        self.trace.append({"read": kind, "endpoint": decision["endpoint"], "at": self.now, "budget": budget})
        if frame.get("read") != kind:
            return None
        seconds = frame.get("seconds", 0)
        if type(seconds) is not int or seconds < 0:
            return None
        self.now += min(budget, seconds)
        if seconds >= budget or frame.get("error"):
            return None
        response = frame.get("body")
        return response if isinstance(response, dict) else None

    def wait(self, seconds):
        self.trace.append({"wait": seconds, "at": self.now})
        self.now += seconds


def poll_fixture_child(journal, delivery, clock_path, run_blood, sync):
    """Poll a receipt already written to the journal; never dispatch or retry a write."""
    transport = ScriptedHostReads(delivery["now"], delivery.get("reads", []))
    if clock_path.exists() and transport.now < json.loads(clock_path.read_text())["now"]:
        return None, {"action": "hold", "diagnostic": "Host poll clock moved backwards; do not race recovery", "trace": []}
    reconcile = delivery["event"] == "ReconcileHost"
    interrupt_after = delivery.get("interrupt_after")

    def decide(stage, **evidence):
        sync(clock_path, {"now": transport.now})
        try:
            return run_blood("poll-fixture", {"stage": stage, "now": transport.now, "journal": journal,
                                              "reconcile": reconcile, **evidence})
        except ValueError:
            return {"action": "hold", "diagnostic": "Incomplete run evidence"}

    proof = None
    decision = decide("begin")
    polls = 0
    while decision["action"] == "read-run":
        polls += 1
        run = transport.read(decision)
        decision = decide("run", read_failed=run is None, run=run)
        if decision["action"] == "read-jobs":
            jobs = transport.read(decision)
            decision = decide("jobs", read_failed=jobs is None, run=run, jobs=jobs)
            if decision["action"] == "proof":
                proof = {"event": decision["event"], "readback": delivery.get("readback", {}), "run": run, "jobs": jobs,
                         "dispatch": {"workflow_run_id": decision["run_id"], "expected_sha": decision["sha"]}}
        if decision["action"] != "wait":
            break
        transport.wait(decision["wait_seconds"])
        # Persist the next wake before simulating process exit between polls.
        sync(clock_path, {"now": transport.now})
        if polls == interrupt_after:
            decision = {"action": "hold", "diagnostic": "Fixture poll interrupted; child remains pending"}
            break
        decision = decide("begin")
    return proof, decision | {"trace": transport.trace, "now": transport.now}
