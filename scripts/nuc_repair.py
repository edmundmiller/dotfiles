"""Dotfiles owns source selection, independent admission, release and recovery."""

import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

try:
    from scripts import nuc_service_repair as service
except ModuleNotFoundError:  # Direct Actions entrypoint.
    import nuc_service_repair as service

WORKFLOW = ".github/workflows/deploy-nuc.yml"
HEALTH = "Verify HA-runtime email receiver after activation"
GOOD = r'''            probe_rc=0
            curl -fsS --max-time 5 -o /dev/null -w "gatus:8084 HTTP %{http_code}\n" http://127.0.0.1:8084/health || probe_rc=$?
            curl -fsS --max-time 5 -o /dev/null -w "ha-monitor:8124 HTTP %{http_code}\n" http://127.0.0.1:8124/health || probe_rc=$?
            exit "$probe_rc"
'''
BAD = GOOD.replace("probe_rc", "status")


def candidate(proposal, *, enabled, run, failed_steps, main, source):
    """Only proposal comes from Pi. The owner reads the rest independently."""
    if enabled != "probe-only" or not re.fullmatch(r"[0-9a-f]{40}", main):
        raise ValueError("Disabled or stale deployment")
    if (run["head_repository"]["full_name"] != "edmundmiller/dotfiles" or run["head_branch"] != "main"
            or run["path"] != WORKFLOW or run["event"] != "workflow_dispatch" or run["head_sha"] != main
            or run["display_title"] != f"Deploy NUC {main}" or run["conclusion"] != "failure"
            or run["status"] != "completed" or failed_steps != [HEALTH]):
        raise ValueError("Not an isolated health probe failure")
    if proposal != {"fix": "zsh-probe-rc", "run": run["id"], "attempt": run["run_attempt"], "base": main}:
        raise ValueError("Proposal does not match the failed attempt")
    if source.count(BAD) != 1 or GOOD in source:
        raise ValueError("No unique known regression")
    return source.replace(BAD, GOOD)


def restore_source(*, enabled, main, repair, parent, current):
    """Only restore this workflow edit if it is still the exact deployed diff."""
    if (enabled != "probe-only" or main != repair or not re.fullmatch(r"[0-9a-f]{40}", repair)
            or parent.count(BAD) != 1 or GOOD in parent or current != parent.replace(BAD, GOOD)):
        raise ValueError("Refusing to restore over a different change")
    return parent


REPO = "edmundmiller/dotfiles"
API = f"repos/{REPO}"
ACTIVE = "Confirm unchanged NUC generation for probe repair"
MODE = "probe-only"


def api(path, body=None):
    args = ["gh", "api", path]
    if body is not None:
        args.extend(["--input", "-"])
    return json.loads(subprocess.check_output(args, input=json.dumps(body) if body else None,
                                              text=True, timeout=30))


def source_at(sha, path=WORKFLOW):
    return base64.b64decode(api(f"{API}/contents/{path}?ref={sha}")["content"]).decode()


def notify(action, run, scope=None, recovery=None):
    data = dict(action=action, run=run["id"], attempt=run["run_attempt"], base=run["head_sha"])
    if recovery:
        data["recovery"] = recovery
    if action == "escalate" and os.environ.get("NUC_FAILURE_SIGNATURE"):
        data["signature"] = os.environ["NUC_FAILURE_SIGNATURE"]
    if scope is not None:
        data["scope"] = scope
    body = json.dumps(data).encode()
    query = urlencode({"audience": "incident-pi:" + hashlib.sha256(body).hexdigest()})
    request = Request(os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"] + "&" + query,
                      headers={"Authorization": "Bearer " + os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"]})
    with urlopen(request, timeout=15) as response:
        token = json.load(response)["value"]
    endpoint = "https://family-ops-issues-dispatcher.edmund-a-miller.workers.dev/nuc"
    request = Request(endpoint, data=body, headers={"Authorization": "Bearer " + token,
                      "User-Agent": f"dotfiles-nuc-repair/1.0 (+https://github.com/{REPO})",
                      "Content-Type": "application/json"})
    for attempt in range(9):
        try:
            with urlopen(request, timeout=115) as response:
                if action in ("escalate", "recovered"):
                    if response.status != 202:
                        raise ValueError("Escalation not accepted")
                    return
                return json.loads(response.read(64_001))
        except HTTPError as error:
            # Retry only the owner's explicit pre-claim refusal. A timeout,
            # duplicate claim or unknown response could already own work.
            if (action not in ("probe", "sandbox", "unknown", "replay") or attempt == 8
                    or error.code != 503 or error.headers.get("Retry-After") != "15"
                    or error.headers.get("x-incident-pi-admission") != "unclaimed"):
                raise
            error.close()
            time.sleep(15)


def jobs(run):
    result = api(f'{API}/actions/runs/{run["id"]}/attempts/{run["run_attempt"]}/jobs?per_page=100')
    if len(result["jobs"]) != result["total_count"]:
        raise ValueError("Incomplete run evidence")
    return result["jobs"]


def steps(run, result):
    return [step["name"] for job in jobs(run) for step in job.get("steps", []) if step["conclusion"] == result]


def job_log(job):
    # Logs remain in a disposable runner file, never in a model request or
    # artifact. Only fixed predicates cross the sandbox boundary.
    with tempfile.TemporaryFile() as output:
        try:
            subprocess.run(["gh", "api", f'{API}/actions/jobs/{job["id"]}/logs', "--allow-escape-sequences"],
                           stdout=output, stderr=subprocess.DEVNULL, timeout=30, check=True)
        except subprocess.CalledProcessError as error:
            raise RuntimeError(f'Cannot fetch job {job["id"]} log (gh exit {error.returncode}); details suppressed') from None
        if output.tell() > 4_000_000:
            return ""
        output.seek(0)
        return output.read().decode("utf-8", errors="replace")


def failure_observation(run):
    run_jobs = jobs(run)
    if (len(run_jobs) == 2 and run["path"] == WORKFLOW
            and any(job["name"] == "wait-for-ci" and job["conclusion"] in
                    ("failure", "timed_out", "startup_failure") for job in run_jobs)
            and any(job["name"] == "deploy" and job["conclusion"] == "skipped" for job in run_jobs)):
        return "ci-gate-failure"
    failed = [job for job in run_jobs if job["conclusion"] == "failure"]
    if len(failed) == 1:
        logs = job_log(failed[0])
        if "protected unit gatus.service would change; refusing activation" in logs:
            return "protected-gatus-change"
        if ("note4c-voice.service" in logs and re.search(
                r"(?:/dev/amp-note4c-port/serial[^\n]*(?:No such file|ENOENT|not found)|"
                r"(?:No such file|ENOENT|not found)[^\n]*/dev/amp-note4c-port/serial)", logs)):
            return "absent-serial-device"
        if re.search(r"[\w-]+\.service: (?:start operation|start job|start) timed out", logs, re.I):
            return "service-start-timeout"
    return "build-or-activation-failure"


def health_signature(run):
    fallback = "HA post-activation checks"
    try:
        checks = [job for job in jobs(run) if any(step["name"] == HEALTH and step["conclusion"] == "failure"
                                                 for step in job.get("steps", []))]
        if len(checks) != 1:
            return fallback
        log = job_log(checks[0])
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        return fallback
    probes = re.findall(r"(?m)^\S+Z (gatus:8084|ha-monitor:8124) HTTP (\d{3})\r?$", log)
    if [name for name, _ in probes] != ["gatus:8084", "ha-monitor:8124"]:
        return fallback
    gatus, monitor = (code for _, code in probes)
    if gatus == "200" and (monitor == "000" or monitor >= "400"):
        return "HA monitor HTTP 503" if monitor == "503" else "HA monitor health check"
    if monitor == "200" and (gatus == "000" or gatus >= "400"):
        return "Gatus health check"
    return fallback


def record_signature(signature):
    if os.environ.get("GITHUB_ENV"):
        with open(os.environ["GITHUB_ENV"], "a") as output:
            print(f"NUC_FAILURE_SIGNATURE={signature}", file=output)


class PendingHostCheck(TimeoutError):
    """The guarded child still owns activation/recovery. Never race its write."""


def check_host(sha, operation):
    try:
        receipt = api(f"{API}/actions/workflows/deploy-nuc.yml/dispatches", {
            "ref": "main", "inputs": {"operation": operation, "expected_sha": sha}, "return_run_details": True})
    except Exception:
        raise PendingHostCheck("Dispatch outcome unknown; do not replay or race recovery") from None
    deadline = time.monotonic() + (1440 if operation == "repair-service" else 660)
    while time.monotonic() < deadline:
        try:
            check = api(f'{API}/actions/runs/{receipt["workflow_run_id"]}')
        except Exception:
            raise PendingHostCheck(f"Cannot read host check {receipt['workflow_run_id']}; recovery still belongs to it") from None
        if check["status"] == "completed":
            if check["head_sha"] != sha:
                raise PendingHostCheck("Host check identity mismatch; do not race recovery")
            if check["conclusion"] != "success":
                if operation == "repair-service":
                    try:
                        started = [job for job in jobs(check) if any(
                            step["name"] == "Fetch, build, activate and verify on the NUC"
                            and step["conclusion"] != "skipped" for step in job.get("steps", []))]
                        for job in started:
                            log = job_log(job)
                            if "repair_rollback=verified_previous_closure" not in log:
                                if re.search(r"(?m)^\S+Z repair_rollback=ha_down\r?$", log):
                                    record_signature("HA down after rollback")
                                raise PendingHostCheck("Host recovery unconfirmed; do not restore source or replay activation")
                    except Exception:
                        raise PendingHostCheck("Host recovery unconfirmed; do not restore source or replay activation") from None
                raise ValueError("Unverified generation or health")
            try:
                passed = steps(check, "success")
            except Exception:
                raise PendingHostCheck(f"Cannot verify host check {receipt['workflow_run_id']}; do not race recovery") from None
            required = (["Fetch, build, activate and verify on the NUC"] if operation == "repair-service" else
                        [ACTIVE, HEALTH] if operation == "repair-after" else [ACTIVE])
            if not set(required).issubset(passed):
                raise ValueError("Unverified generation or health")
            return
        time.sleep(10)
    raise PendingHostCheck(f"Host check {receipt['workflow_run_id']} is unfinished; do not replay or race recovery")


def publish(expected, text, title, path=WORKFLOW):
    mutation = "mutation($input:CreateCommitOnBranchInput!){createCommitOnBranch(input:$input){commit{oid}}}"
    data = {"branch": {"repositoryNameWithOwner": REPO, "branchName": "main"}, "expectedHeadOid": expected,
            "message": {"headline": title, "body": "NUC-Rollout: publication-only"},
            "fileChanges": {"additions": [
                {"path": path, "contents": base64.b64encode(text.encode()).decode()}]}}
    return api("graphql", {"query": mutation, "variables": {"input": data}})["data"]["createCommitOnBranch"]["commit"]["oid"]


def head():
    return api(f"{API}/git/ref/heads/main")["object"]["sha"]


def release(base, source, fixed, run):
    check_host(base, "repair-before")
    if api(f'{API}/actions/runs/{run["id"]}')["run_attempt"] != run["run_attempt"]:
        raise ValueError("Superseded failure")
    repair = publish(base, fixed, "Keep both NUC health checks working under zsh")
    try:
        check_host(repair, "repair-after")
        if head() != repair or source_at(repair) != fixed:
            raise ValueError("Unverified publication")
    except PendingHostCheck:
        raise
    except Exception:
        restored = restore_source(enabled=MODE, main=head(), repair=repair, parent=source, current=source_at(repair))
        rollback = publish(repair, restored, "Restore NUC probe source after failed verification")
        if head() != rollback or source_at(rollback) != source:
            raise ValueError("Rollback unverified")
        print("Restored exact previous workflow", rollback)
        raise
    print("Verified probe repair", repair)


def service_scope(run):
    base = run["head_sha"]
    if (not re.fullmatch(r"[0-9a-f]{40}", base) or head() != base
            or run["head_repository"]["full_name"] != REPO or run["head_branch"] != "main"
            or run["path"] not in (WORKFLOW, ".github/workflows/nuc-rollout.yml")
            or run["status"] != "completed" or run["conclusion"] not in ("failure", "timed_out", "startup_failure")):
        raise ValueError("Not a current, trusted deployment failure")
    observation = failure_observation(run)
    if observation == "ci-gate-failure":
        raise ValueError("CI gate failed before host access; service repair is not applicable")
    files = api(f"{API}/commits/{base}")["files"]
    if len(files) >= 300:
        raise ValueError("Incomplete source selection evidence")
    paths = [f["filename"] for f in files if f["status"] != "removed" and
             re.fullmatch(r"(?:hosts/nuc|modules/services)/(?:[\w-]+/)*[\w-]+\.nix", f["filename"])]
    selected = {"protected-gatus-change": service.HOST, "absent-serial-device": service.VOICE}.get(observation)
    if selected:
        # A rollout can span several commits; the failing service need not be
        # in the final commit. The evidence and admission policy still bind it.
        paths = [selected] + [path for path in paths if path != selected]
    # One owner-selected source and one paid attempt. Mixed host files are
    # excerpted by policy; unknown modules cannot acquire a writer implicitly.
    for path in paths:
        try:
            return service.scope(path, source_at(base, path), observation)
        except ValueError:
            continue
    raise ValueError("No approved source sandbox for this failure")


def release_service(run, proposal):
    base = run["head_sha"]
    request = service_scope(run)
    if proposal != dict(fix="sandbox", run=run["id"], attempt=run["run_attempt"], base=base,
                        candidate=proposal.get("candidate")):
        raise ValueError("Candidate is not bound to this failed deployment")
    path = request["path"]
    original = source_at(base, path)
    fixed, name = service.admit(original, request, proposal["candidate"])
    # The transaction checks its live baseline under the host lock. Requiring
    # green CI on the broken source here would prevent repairs of CI failures.
    if api(f'{API}/actions/runs/{run["id"]}')["run_attempt"] != run["run_attempt"]:
        raise ValueError("Superseded deployment attempt")
    repair = publish(base, fixed, "Try validated service repair " + name, path)
    try:
        check_host(repair, "repair-service")
        if head() != repair or source_at(repair, path) != fixed:
            raise ValueError("Repair no longer the exact source tip")
    except PendingHostCheck:
        # The child keeps its own host lock and captured-closure recovery. An
        # unfinished dispatch never earns fix credit or a learned repair.
        raise
    except Exception:
        if head() != repair or source_at(repair, path) != fixed:
            raise ValueError("Refusing to restore over a different source change") from None
        restored = publish(repair, original, "Restore source after failed service repair", path)
        if head() != restored or source_at(restored, path) != original:
            raise ValueError("Source restoration unconfirmed")
        raise
    record = dict(name=name, path=path, source=base, repair=repair,
                  before=hashlib.sha256(original.encode()).hexdigest(),
                  after=hashlib.sha256(fixed.encode()).hexdigest(), failedRun=run["id"])
    learned = publish(repair, json.dumps(record, indent=2) + "\n", "Remember verified service repair " + name,
                      f".github/incident-pi-repairs/{name}.json")
    if head() != learned:
        raise ValueError("Named repair publication unconfirmed")
    print("Verified and named service repair", name, repair, learned)


def replay(fixed, original):
    # Execute only the fixed, allowlisted fragment with local stand-ins for both endpoints.
    if fixed != original.replace(BAD, GOOD):
        raise ValueError("Unexpected edit")
    for fragment, failure, expected in [(BAD, 0, 1), (GOOD, 0, 0), (GOOD, 1, 22), (GOOD, 2, 22)]:
        script = 'readonly status=0; n=0; fail=$1; curl() { n=$((n+1)); echo "$n"; if (( n == fail )); then return 22; fi; }\n'
        result = subprocess.run(["bash", "-ec", script + fragment, "probe", str(failure)],
                                capture_output=True, text=True, timeout=5)
        if result.returncode != expected or (fragment == GOOD and result.stdout != "1\n2\n"):
            raise ValueError("Unexpected probe behavior")
    revision = hashlib.sha256(fixed.encode()).hexdigest()[:40]
    if restore_source(enabled=MODE, main=revision, repair=revision, parent=original, current=fixed) != original:
        raise ValueError("Restore failed")
    print("Historical failure reproduced; live proposal verified both probes and each failure; source restored in memory")


def recovery_track(run, passed, failed):
    if (run["path"] != WORKFLOW or run["event"] != "workflow_dispatch" or run["head_branch"] != "main"
            or run["head_repository"]["full_name"] != REPO or run["status"] != "completed"):
        return None
    success = run["conclusion"] == "success"
    if run["display_title"].startswith("Roll out NUC "):
        if not success or "Confirm verified NUC rollout for incident recovery" in passed:
            return "rollout"
    for track, verify in [("lab-system", "Install or reboot only nuc-lab and verify the new root"),
                          ("ha-home-system", "Verify or release Home Assistant directly on nuc-home")]:
        build = f"Admit and build NUC ({track})"
        if success and build in passed and verify in passed:
            return track
        if not success and (build in failed or (build in passed and verify in failed)):
            return track
    return None


def main(command):
    if command == "replay":
        run = api(f"{API}/actions/runs/50195390989/attempts/1")
    else:
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())["workflow_run"]
        if command == "recovered":
            if event["conclusion"] != "success":
                raise ValueError("Expected a successful deployment")
            track = recovery_track(event, steps(event, "success"), [])
            if track:
                return notify("recovered", event, recovery=dict(track=track, at=event["run_started_at"]))
            return
        if command == "escalate":
            track = os.environ.get("NUC_FAILURE_TRACK")
            if track and not os.environ.get("NUC_FAILURE_SIGNATURE"):
                return notify("escalate", event, recovery=dict(track=track, at=event["updated_at"]))
            return notify("escalate", event)
        run = api(f'{API}/actions/runs/{event["id"]}')
        if run["run_attempt"] != event["run_attempt"]:
            # A green wake-up or skipped deploy is not recovery. Only a newer
            # exact deployment with activation and both receiver checks passed
            # can dismiss old work, before any repair publication starts.
            if (run["run_attempt"] > event["run_attempt"] and run["id"] == event["id"]
                    and run["head_sha"] == event["head_sha"]
                    and run["head_repository"]["full_name"] == REPO and run["head_branch"] == "main"
                    and run["path"] == WORKFLOW and run["event"] == "workflow_dispatch"
                    and run["display_title"] == event["display_title"] == f'Deploy NUC {run["head_sha"]}'
                    and run["status"] == "completed" and run["conclusion"] == "success"
                    and {"Fetch, build, activate and verify on the NUC", HEALTH,
                         "Verify HA-runtime Notion receiver after activation", "Record deployed revision"}
                    .issubset(steps(run, "success"))):
                print("Failure superseded by verified deployment rerun", run["id"], run["run_attempt"])
                return
            raise ValueError("Superseded attempt")
    base = run["head_sha"]
    failed = steps(run, "failure")
    if command == "propose" and os.environ.get("GITHUB_ENV") and run["conclusion"] == "failure":
        track = recovery_track(run, steps(run, "success"), failed)
        if track:
            with open(os.environ["GITHUB_ENV"], "a") as output:
                print(f"NUC_FAILURE_TRACK={track}", file=output)
    if command == "propose" and len(failed) == 1:
        signature = {
            "Inspect running HA without activation": "HA inspection",
            "Capture HA adoption baseline without changing configuration or state": "HA baseline",
            "Verify HA adoption prerequisites without changing live configuration or state": "HA adoption",
            "Run the approved HA adoption operation": "HA adoption",
            "Refresh and verify the declarative HA dashboard without restarting HA": "HA dashboard",
            "Require main to still match the authorized revision after CI": "CI gate",
            "Require successful main CI for this exact commit": "CI gate",
            "Wait for exact-main CI in GitHub": "CI gate",
            "Fetch, build, activate and verify on the NUC": "activation",
        }.get(failed[0])
        if failed == [HEALTH]:
            record_signature(health_signature(run))
        elif signature:
            record_signature(signature)
            if signature.startswith("HA "):
                raise ValueError("HA operation failed; automatic Nix service repair is not applicable")
    source = source_at(base)
    receipt = Path(os.environ["RUNNER_TEMP"]) / "proposal.json"
    if command == "release":
        proposal = json.loads(receipt.read_text())
        if proposal.get("fix") == "sandbox":
            return release_service(run, proposal)
    else:
        action = "probe" if BAD in source and failed == [HEALTH] else "unknown"
        if command != "replay" and action == "unknown":
            request = service_scope(run)
            service.parsed("{}")  # Evaluator availability before any paid call.
            proposal = notify("sandbox", run, request)
            service.admit(source_at(base, request["path"]), request, proposal.get("candidate"))
            receipt.write_text(json.dumps(proposal))
            with open(os.environ["GITHUB_OUTPUT"], "a") as output:
                print("fix=sandbox", file=output)
            return
        proposal = notify("replay" if command == "replay" else action, run)
    fixed = candidate(proposal, enabled=MODE, run=run, failed_steps=failed,
                      main=base if command == "replay" else head(), source=source)
    if command == "replay":
        replay(fixed, source)
    elif command == "propose":
        receipt.write_text(json.dumps(proposal))
        with open(os.environ["GITHUB_OUTPUT"], "a") as output:
            print("fix=zsh-probe-rc", file=output)
    elif command == "release":
        release(base, source, fixed, run)


if __name__ == "__main__":
    main(sys.argv[1])
