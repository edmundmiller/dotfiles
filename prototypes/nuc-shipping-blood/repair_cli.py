#!/usr/bin/env python3
"""Unswitched Blood NUC repair adapter for GitHub Actions and local HTTP tests."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from fixture_driver import blood_fixture_turn, sync_fixture_receipt
from github_transport import GitHubTransport
from repair_journal import RepairWriteJournal
from repair_transport import DEPLOY_WORKFLOW, REPAIR_API, github_head, github_jobs, github_job_log, github_source, repair_notice
from repair_transaction import release_repair


def workflow_output(variable, name, value):
    if "\n" in value or "\r" in value:
        raise ValueError("Invalid NUC workflow output")
    if variable in os.environ:
        with open(os.environ[variable], "a") as stream:
            print(f"{name}={value}", file=stream)


def steps_with(jobs, conclusion):
    return [step["name"] for job in jobs["jobs"] for step in job.get("steps", []) if step["conclusion"] == conclusion]


def repair_source_evidence(github, document, jobs):
    run = document["run"]
    # Classification is pure and CI skips must not fetch logs or source.
    command = document | {"command": "observe-failure", "jobs": jobs}
    observed = blood_fixture_turn("repair-fixture", command)
    if observed["action"] == "refuse":
        raise ValueError(observed["diagnostic"])
    failed = [job for job in jobs["jobs"] if job["conclusion"] == "failure"]
    if len(failed) == 1:
        failed[0]["log"] = github_job_log(github, failed[0])
    observed = blood_fixture_turn("repair-fixture", command)
    sha = run["head_sha"]
    evidence = github.json(f"{REPAIR_API}/commits/{sha}")["files"]
    if len(evidence) >= 300:
        raise ValueError("Incomplete source selection evidence")
    selected = {"protected-gatus-change": "hosts/nuc/default.nix", "absent-serial-device": "hosts/nuc/note4c-voice.nix"}.get(observed["signature"])
    if selected:
        document["known_source"] = github_source(github, sha, selected)
    files = []
    for item in evidence:
        path = item["filename"]
        if item["status"] != "removed" and re.fullmatch(r"(?:hosts/nuc|modules/services)/(?:[\w-]+/)*[\w-]+\.nix", path):
            files.append({"path": path, "status": item["status"], "source": github_source(github, sha, path)})
    document.update(jobs=jobs, files=files)


def repair_command(command, github):
    journal = None if command == "replay" else RepairWriteJournal()
    document = {"command": command}
    if command == "replay":
        run = github.json(f"{REPAIR_API}/actions/runs/50195390989/attempts/1")
    else:
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())["workflow_run"]
        document["event"] = event
        if command == "escalate":
            document["signature"] = os.environ.get("NUC_FAILURE_SIGNATURE", "")
            plan = blood_fixture_turn("repair-command", document)
            if plan["action"] != "escalate":
                raise ValueError(plan["diagnostic"])
            payload = {"action": "escalate", "run": plan["run_id"], "attempt": plan["attempt"], "base": plan["sha"]}
            if plan["signature"]:
                payload["signature"] = plan["signature"]
            repair_notice(payload, event, journal)
            return
        run = github.json(f'{REPAIR_API}/actions/runs/{int(event["id"])}')
    document["run"] = run
    if command != "replay" and run["run_attempt"] != document["event"]["run_attempt"]:
        document["passed"] = steps_with(github_jobs(github, run), "success") if run["conclusion"] == "success" else []
        plan = blood_fixture_turn("repair-command", document)
        if plan["action"] == "dismiss":
            print(plan["diagnostic"])
            return
        raise ValueError(plan["diagnostic"])
    if command == "release":
        proposal_path = Path(os.environ["RUNNER_TEMP"]) / "proposal.json"
        document["proposal"] = json.loads(proposal_path.read_text())
        return release_repair(github, journal, document, prepare_repair_document)
    prepare_repair_document(github, document)
    plan = blood_fixture_turn("repair-command", document)
    if plan["action"] == "refuse":
        raise ValueError(plan["diagnostic"])
    payload = {"action": plan["action"], "run": plan["run_id"], "attempt": plan["attempt"], "base": plan["sha"]}
    if plan["action"] == "sandbox":
        payload["scope"] = {key: plan[key] for key in ("path", "source", "observation")}
    proposal = repair_notice(payload, run, journal)
    admitted = document | {"command": plan["admission"], "proposal": proposal}
    if command == "replay":
        result = blood_fixture_turn("replay-probe-fixture", admitted)
        if result["action"] != "replayed":
            raise ValueError(result["diagnostic"])
        run_fixed_probe_replay(result)
        print("Historical failure reproduced; live proposal verified both probes and each failure; source restored in memory")
        return
    result = blood_fixture_turn("repair-fixture", admitted)
    if result["action"] != "admit":
        raise ValueError(result["diagnostic"])
    sync_fixture_receipt(Path(os.environ["RUNNER_TEMP"]) / "proposal.json", proposal)
    workflow_output("GITHUB_OUTPUT", "fix", proposal["fix"])


def run_fixed_probe_replay(result):
    # Fragments are package literals emitted by Blood, never workflow or model input.
    setup = 'readonly status=0; n=0; fail=$1; curl() { n=$((n+1)); echo "$n"; if (( n == fail )); then return 22; fi; }\n'
    for name, failure, case in zip(("known_bad", "known_good", "known_good", "known_good"), (0, 0, 1, 2), result["cases"], strict=True):
        replay = subprocess.run(["/bin/bash", "-ec", setup + result[name], "probe", str(failure)],
                                capture_output=True, text=True, timeout=5, env={"PATH": "/nonexistent"})
        if replay.returncode != case["exit_code"] or len(replay.stdout.splitlines()) != case["attempted"]:
            raise ValueError("Unexpected probe behavior")


def prepare_repair_document(github, document):
    run = document["run"]
    sha = run["head_sha"]
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("Disabled or stale deployment")
    document["main"] = sha if document["command"] == "replay" else github_head(github)
    jobs = github_jobs(github, run)
    failed = steps_with(jobs, "failure")
    document["failed"] = failed
    if document["command"] == "propose":
        signature = blood_fixture_turn("repair-fixture", {"command": "classify-step", "failed": failed})
        if signature["signature"]:
            workflow_output("GITHUB_ENV", "NUC_FAILURE_SIGNATURE", signature["signature"])
        if signature["action"] == "refuse":
            raise ValueError(signature["diagnostic"])
        observed = blood_fixture_turn("repair-fixture", document | {"command": "observe-failure", "jobs": jobs})
        if observed["action"] == "refuse":
            raise ValueError(observed["diagnostic"])
    document["source"] = github_source(github, sha, DEPLOY_WORKFLOW)
    if (document["command"] == "release" and document["proposal"].get("fix") == "sandbox") or (
            document["command"] == "propose" and not (failed == ["Verify HA-runtime email receiver after activation"]
                                                      and '            status=0\n' in document["source"])):
        repair_source_evidence(github, document, jobs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["propose", "release", "escalate", "replay"])
    args = parser.parse_args()
    try:
        repair_command(args.command, GitHubTransport())
        return 0
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print(f"NUC repair stopped: {error}", file=sys.stderr)
    except (KeyError, TypeError, IndexError):
        print("NUC repair stopped: Missing or malformed fixture or workflow evidence", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
