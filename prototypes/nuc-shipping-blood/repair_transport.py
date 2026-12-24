"""GitHub evidence, OIDC requests, and repair notice transport for Blood."""
import base64
import hashlib
import json
import os
import time
from urllib.parse import urlencode, urlsplit

from fixture_driver import blood_fixture_turn
from github_transport import HttpStatus, decode_http_json, http_response, loopback_override

REPOSITORY = "edmundmiller/dotfiles"
REPAIR_API = f"repos/{REPOSITORY}"
DEPLOY_WORKFLOW = ".github/workflows/deploy-nuc.yml"
ACTIVATION = "Fetch, build, activate and verify on the NUC"


def github_source(github, sha, path=DEPLOY_WORKFLOW):
    from urllib.parse import quote
    body = github.json(f"{REPAIR_API}/contents/{quote(path, safe='/')}?ref={sha}")
    try:
        return base64.b64decode(body["content"]).decode()
    except (TypeError, KeyError, ValueError):
        raise ValueError("Invalid source readback") from None


def github_head(github):
    return github.json(f"{REPAIR_API}/git/ref/heads/main")["object"]["sha"]


def github_jobs(github, run, *, logs=False, timeout=30):
    deadline = time.monotonic() + timeout
    result = github.json(f'{REPAIR_API}/actions/runs/{int(run["id"])}/attempts/{int(run["run_attempt"])}/jobs?per_page=100', timeout=timeout)
    if result["total_count"] != len(result["jobs"]):
        raise ValueError("Incomplete run evidence")
    if logs:
        for job in result["jobs"]:
            if job["conclusion"] == "failure" or any(step["name"] == ACTIVATION and step["conclusion"] != "skipped" for step in job.get("steps", [])):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise ValueError("NUC host job evidence timed out")
                job["log"] = github_job_log(github, job, timeout=remaining)
    return result


def github_job_log(github, job, *, timeout=30):
    endpoint = f'{REPAIR_API}/actions/jobs/{int(job["id"])}/logs'
    deadline = time.monotonic() + timeout
    try:
        try:
            _, _, body = github.raw(endpoint, limit=4_000_000, timeout=timeout)
        except HttpStatus as error:
            if error.status != 302:
                raise
            signed = error.headers.get("Location", "")
            target = urlsplit(signed)
            host = target.hostname or ""
            allowed = (target.scheme == "https" and target.port in {None, 443}
                       and (host.endswith(".actions.githubusercontent.com") or host.endswith(".blob.core.windows.net")))
            if os.environ.get("NUC_TEST_GITHUB_API"):
                allowed = signed.startswith(github.base + "/")
            remaining = deadline - time.monotonic()
            if not allowed or target.username or target.password or target.fragment or remaining <= 0:
                raise ValueError("Untrusted job log redirect") from None
            _, _, body = http_response(signed, None, limit=4_000_000, timeout=remaining)
        return body.decode(errors="replace")
    except (ValueError, TypeError):
        raise ValueError(f'Cannot fetch job {int(job["id"])} log; details suppressed') from None


def repair_oidc_token(body):
    url = os.environ.get("ACTIONS_ID_TOKEN_REQUEST_URL", "")
    try:
        parts = urlsplit(url)
        allowed_test = os.environ.get("NUC_TEST_INCIDENT_API") and parts.hostname in {"127.0.0.1", "::1"}
        if not (parts.scheme == "https" or (parts.scheme == "http" and allowed_test)) or parts.username or parts.password or not parts.hostname or parts.fragment:
            raise ValueError("Invalid Actions OIDC endpoint")
        query = urlencode({"audience": "incident-pi:" + hashlib.sha256(body).hexdigest()})
        _, _, response = http_response(url + ("&" if parts.query else "?") + query,
                                       os.environ.get("ACTIONS_ID_TOKEN_REQUEST_TOKEN", ""), timeout=15, limit=64_001)
        token = decode_http_json(response)["value"]
        if not isinstance(token, str) or not token:
            raise ValueError("Empty OIDC token")
        return token
    except (ValueError, KeyError, TypeError):
        raise ValueError("Actions OIDC token unavailable") from None


def repair_notice(payload, run, journal):
    endpoint = loopback_override("NUC_TEST_INCIDENT_API", "https://family-ops-issues-dispatcher.edmund-a-miller.workers.dev") + "/nuc"
    body = json.dumps(payload).encode()
    digest = hashlib.sha256(body).hexdigest()
    action = payload["action"]

    def send(state, save):
        attempt = state.get("attempt", 0) if state else 0
        token = repair_oidc_token(body)
        while attempt <= 8:
            if state and state.get("phase") == "unclaimed":
                time.sleep(max(0, min(15, state["next_at"] - time.time())))
            if save:
                save(phase="unknown", attempt=attempt, digest=digest)
            try:
                status, _, result = http_response(endpoint, token, payload=body, timeout=115, limit=64_001)
            except HttpStatus as error:
                reply = blood_fixture_turn("repair-fixture", {"command": "notice-result", "action": action,
                    "retry": attempt, "http": error.status, "after": error.headers.get("Retry-After", ""),
                    "admission": error.headers.get("x-incident-pi-admission", "")})
                if reply["action"] != "wait-15-seconds":
                    raise ValueError("Repair notice outcome unknown or refused; do not replay") from None
                attempt += 1
                state = {"phase": "unclaimed", "attempt": attempt, "next_at": time.time() + 15}
                if save:
                    save(digest=digest, **state)
                continue
            if action == "escalate":
                if status != 202:
                    raise ValueError("Escalation not accepted")
                result = None
            else:
                result = decode_http_json(result)
                if not isinstance(result, dict):
                    raise ValueError("Repair notice reply missing or invalid")
            if save:
                save(phase="confirmed", result=result, digest=digest)
            return result
        raise ValueError("Repair notice outcome unknown or refused; do not replay")

    if journal is None:  # Historical replay only; no publication or host dispatch.
        if action != "replay":
            raise ValueError("NUC_REPAIR_JOURNAL_DIR is required for repair writes")
        return send(None, None)
    with journal.slot(run, "notice-" + action, payload["base"]) as (key, state, save):
        if state and state.get("digest") != digest:
            raise ValueError(f"NUC repair notice evidence changed; do not replay: {key}")
        if state and state.get("phase") == "confirmed":
            return state["result"]
        if state and state.get("phase") != "unclaimed":
            raise ValueError(f"NUC repair write is terminal-unknown; do not replay: {key}")
        try:
            return send(state, save)
        except ValueError as error:
            if str(error) == "Actions OIDC token unavailable":
                raise
            raise ValueError(f"NUC repair write is terminal-unknown; do not replay: {key}") from None