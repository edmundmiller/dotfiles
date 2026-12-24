"""Drive the Blood release machine using durable write slots and GitHub readback."""
import base64
import re
import time

from fixture_driver import blood_fixture_turn
from repair_transport import DEPLOY_WORKFLOW, REPAIR_API, REPOSITORY, github_head, github_jobs, github_source


def revision(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}", value) is not None


def publication(github, journal, run, effect, operation, title):
    """An uncertain CAS send is fenced even if a second CAS might now fail."""
    expected = effect["expected_sha"]
    query = "mutation($input:CreateCommitOnBranchInput!){createCommitOnBranch(input:$input){commit{oid}}}"
    payload = {"query": query, "variables": {"input": {
        "branch": {"repositoryNameWithOwner": REPOSITORY, "branchName": "main"}, "expectedHeadOid": expected,
        "message": {"headline": title, "body": "NUC-Rollout: publication-only"},
        "fileChanges": {"additions": [{"path": effect["path"], "contents": base64.b64encode(effect["source"].encode()).decode()}]},
    }}}
    return journal.write_once(run, operation, expected,
                              lambda: github.json("graphql", payload)["data"]["createCommitOnBranch"]["commit"]["oid"], revision)


def dispatch_host(github, journal, run, effect):
    expected = effect["expected_sha"]
    operation = effect["operation"]

    def send():
        result = github.json(f"{REPAIR_API}/actions/workflows/deploy-nuc.yml/dispatches", {
            "ref": "main", "inputs": {"operation": operation, "expected_sha": expected}, "return_run_details": True})
        return {"workflow_run_id": result["workflow_run_id"], "expected_sha": expected, "accepted_at": int(time.time())}

    return journal.write_once(run, operation, expected, send, lambda result: isinstance(result, dict)
        and type(result.get("workflow_run_id")) is int and result["workflow_run_id"] > 0
        and result.get("expected_sha") == expected and type(result.get("accepted_at")) is int)


def poll_host(github, state):
    """Read only the accepted child; a failed request never restarts a dispatch."""
    started = state["child_started_at"]
    wall_now = int(time.time())
    if not isinstance(started, int) or wall_now < started:
        raise ValueError("Host poll clock moved backwards; do not race recovery")
    start = time.monotonic()

    def poll(stage, **inputs):
        return blood_fixture_turn("poll-fixture", {"journal": state, "stage": stage,
                                                   "now": wall_now + int(time.monotonic() - start), **inputs})

    reply = poll("begin")
    while reply["action"] == "read-run":
        try:
            child = github.json(reply["endpoint"], timeout=reply["read_budget"])
        except (ValueError, OSError):
            child = None
        reply = poll("run", run=child, read_failed=child is None)
        if reply["action"] == "wait":
            time.sleep(reply["wait_seconds"])
            reply = poll("begin")
            continue
        if reply["action"] == "read-jobs":
            try:
                jobs = github_jobs(github, child, logs=state["service"] and child["conclusion"] != "success",
                                   timeout=reply["read_budget"])
            except (ValueError, OSError, TypeError, KeyError):
                jobs = None
            reply = poll("jobs", run=child, jobs=jobs, read_failed=jobs is None)
            if reply["action"] == "proof":
                return {"event": reply["event"], "run": child, "jobs": jobs,
                        "dispatch": {"workflow_run_id": reply["run_id"], "expected_sha": reply["sha"]}}
        break
    if reply.get("signature") == "HA down after rollback":
        from repair_cli import workflow_output
        workflow_output("GITHUB_ENV", "NUC_FAILURE_SIGNATURE", reply["signature"])
    raise ValueError(reply.get("diagnostic") or "Host recovery unconfirmed; do not restore source or replay activation")


def release_repair(github, journal, document, prepare):
    run = document["run"]
    base = run["head_sha"]
    # Hold the transition lock across effects; each effect has its own atomic fence.
    with journal.slot(run, "release", base) as (_, transaction, save):
        if transaction is None:
            prepare(github, document)
            plan = blood_fixture_turn("repair-command", document)
            if plan["action"] != "release":
                raise ValueError(plan["diagnostic"])
            admission = blood_fixture_turn("release-fixture", document | {"command": plan["admission"]})
            if admission["diagnostic"]:
                raise ValueError(admission["diagnostic"])
            state = admission["journal"]
            pending = None
            restored = False
            save(state=state, pending=None, restored=False)
        else:
            state = transaction["state"]
            pending = transaction["pending"]
            restored = transaction["restored"]

        def readback(record_path=None, commit=None):
            latest = github.json(f'{REPAIR_API}/actions/runs/{run["id"]}')
            if latest["id"] != run["id"] or latest["head_sha"] != base:
                raise ValueError("Superseded deployment attempt")
            main = github_head(github)
            if not revision(main):
                raise ValueError("Invalid repair head evidence")
            evidence = {"main": main, "source": github_source(github, main, state["path"]), "latest_attempt": latest["run_attempt"]}
            if commit:
                parents = github.json(f"{REPAIR_API}/git/commits/{commit}")["parents"]
                if len(parents) != 1:
                    raise ValueError("Unverified publication parent")
                evidence.update(commit=commit, parent=parents[0]["sha"])
            if record_path:
                evidence["record"] = github_source(github, main, record_path)
            return evidence

        def step(event, evidence, **extra):
            response = blood_fixture_turn("release-fixture", {"journal": state, "event": event, "readback": evidence, **extra})
            if response["diagnostic"]:
                raise ValueError(response["diagnostic"])
            state.update({key: response[key] for key in ("phase", "repair", "child_run_id", "child_started_at")})
            return response

        while state["phase"] != "Finished":
            if pending is None and state["phase"] in {"BeforeUnknown", "HostUnknown"}:
                proof = poll_host(github, state)
                event = proof.pop("event")
                step(event, readback(), **proof)
                save(state=state, pending=None, restored=restored)
                continue
            if pending is None:
                pending = step("Drive", readback())
                save(state=state, pending=pending, restored=restored)
            # If interrupted before or after send, write_once either owns a fresh
            # unclaimed slot, returns the prior response, or refuses terminal-unknown.
            write = pending["write"]
            latest = github.json(f'{REPAIR_API}/actions/runs/{run["id"]}')
            if latest["id"] != run["id"] or latest["run_attempt"] != run["run_attempt"] or latest["head_sha"] != base:
                raise ValueError("Superseded deployment attempt")
            if write in {"BeforeDispatch", "HostDispatch"}:
                if github_head(github) != pending["expected_sha"]:
                    raise ValueError("Repair no longer the exact source tip")
                receipt = dispatch_host(github, journal, run, pending)
                step("DispatchAccepted", {"latest_attempt": latest["run_attempt"]}, dispatch=receipt,
                     accepted_at=receipt["accepted_at"])
            else:
                operations = {
                    "PublishSource": ("publish-source", "CommitReadback", "Try validated service repair " + state["name"] if state["service"] else "Keep both NUC health checks working under zsh"),
                    "RestoreSource": ("restore-source", "RestoreReadback", "Restore source after failed service repair" if state["service"] else "Restore NUC probe source after failed verification"),
                    "RememberRepair": ("remember-repair", "RecordReadback", "Remember verified service repair " + state["name"]),
                }
                operation, event, title = operations[write]
                commit = publication(github, journal, run, pending, operation, title)
                step(event, readback(pending["path"] if write == "RememberRepair" else None, commit))
                restored = restored or write == "RestoreSource"
            pending = None
            save(state=state, pending=None, restored=restored)
        if restored:
            raise ValueError("Unverified generation or health; restored exact previous source")
        if state["service"]:
            print("Verified and named service repair", state["name"], state["repair"])
        else:
            print("Verified probe repair", state["repair"])