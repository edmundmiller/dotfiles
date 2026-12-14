#!/usr/bin/env python3
"""Report failed main NUC workflows to labeled issues, without host access."""

import html
import io
import json
import os
from pathlib import Path
import re
import subprocess
import zipfile

REPOSITORY = "edmundmiller/dotfiles"
LABEL = "nuc-deploy-failure"
WORKFLOWS = {
    ".github/workflows/deploy-nuc.yml": "Deploy NUC",
    ".github/workflows/nuc-rollout.yml": "NUC rollout",
}
FAILURES = {"failure", "timed_out", "startup_failure"}
ACTIVATE = "Build and activate the selected revision with the published-ancestry guard"
CLASSIFY = "Classify and report the rollout"
GATE = "Fail visibly unless the rollout succeeded or had nothing to do"


def github(endpoint, payload=None, *, paginate=False, raw=False):
    command = ["gh", "api", "--hostname", "github.com", f"repos/{REPOSITORY}/{endpoint}"]
    if payload is not None:
        command += ["--method", "POST", "--input", "-"]
    if paginate:
        command += ["--paginate", "--slurp"]
    data = subprocess.check_output(command, input=json.dumps(payload).encode() if payload is not None else None,
                                   timeout=45)
    return data if raw else json.loads(data)


def rollout_report(run, steps):
    """Read only a small JSON report from this attempt, never logs or extracted files."""
    if run["path"] != ".github/workflows/deploy-nuc.yml" or not any(
        step["name"] == CLASSIFY and step["conclusion"] == "success" for step in steps
    ):
        return {}
    try:
        artifacts = github(f"actions/runs/{run['id']}/artifacts?name=nuc-rollout-report&per_page=100")["artifacts"]
        artifacts = [item for item in artifacts if item["name"] == "nuc-rollout-report"
                     and not item["expired"] and item["created_at"] >= run["run_started_at"]
                     and item["size_in_bytes"] <= 1024 * 1024]
        if not artifacts:
            return {}
        artifact = max(artifacts, key=lambda item: item["id"])
        data = github(f"actions/artifacts/{artifact['id']}/zip", raw=True)
        if len(data) > 1024 * 1024:
            return {}
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entry = archive.getinfo("report.json")
            if entry.file_size > 65536:
                return {}
            report = json.loads(archive.read(entry))
        return report if isinstance(report, dict) else {}
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, KeyError, ValueError, zipfile.BadZipFile):
        # Missing/expired/corrupt reports must never hide an actual workflow failure.
        return {}


def text(value):
    return html.escape(str(value).replace("\n", " ")).replace("@", "&#64;").replace("`", "&#96;")


def report_failure(event):
    source = event["workflow_run"]
    if event["repository"]["full_name"] != REPOSITORY:
        return {"outcome": "ignored"}
    run = github(f"actions/runs/{int(source['id'])}")
    if (run["path"] not in WORKFLOWS or run["head_branch"] != "main"
            or run["head_repository"]["full_name"] != REPOSITORY
            or run["status"] != "completed" or run["conclusion"] not in FAILURES
            or run["run_attempt"] != source["run_attempt"]):
        return {"outcome": "ignored"}
    sha = run["head_sha"]
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("Missing exact workflow revision")
    attempt = f"{run['id']}/attempts/{run['run_attempt']}"
    url = f"https://github.com/{REPOSITORY}/actions/runs/{attempt}"
    pages = github(f"actions/runs/{attempt}/jobs?per_page=100", paginate=True)
    jobs = [job for page in pages for job in page["jobs"]]
    steps = [step for job in jobs for step in job.get("steps", [])]
    failed = [step for step in steps if step.get("conclusion") in FAILURES]
    report = rollout_report(run, steps)
    # A refused busy-agent/lock switch can leave the activation step red even
    # though rollout's final classification succeeds. Suppress only that case.
    previous = report.get("previous")
    if (run["conclusion"] == "failure" and report.get("outcome") == "host_busy"
            and isinstance(previous, str) and re.fullmatch(r"[0-9a-f]{40}", previous)
            and report.get("active") == report["previous"]
            and failed and all(step["name"] == ACTIVATE for step in failed)
            and all(any(step["name"] == ACTIVATE and step["conclusion"] == "failure"
                        for step in job.get("steps", [])) for job in jobs if job.get("conclusion") in FAILURES)
            and any(step["name"] == GATE and step["conclusion"] == "success" for step in steps)):
        return {"outcome": "deferred"}

    workflow = WORKFLOWS[run["path"]]
    key = f"<!-- nuc-failure:{run['path']}:{sha} -->"
    occurrence = f"<!-- nuc-failure-attempt:{attempt} -->"
    lines = [occurrence, f"[{workflow} run {run['id']}, attempt {run['run_attempt']}]({url})",
             f"Workflow revision: `{sha}`. Conclusion: {run['conclusion']}.",
             "This workflow revision is not proof of the selected or active host revision.", "", "Failed jobs/steps:"]
    for page in pages:
        for job in page["jobs"]:
            if job.get("conclusion") in FAILURES:
                names = [text(step["name"]) for step in job.get("steps", []) if step.get("conclusion") in FAILURES]
                lines.append(f"- {text(job['name'])}: {', '.join(names) or 'No failing step metadata available.'}")
    if lines[-1] == "Failed jobs/steps:":
        lines.append("- No failing job/step metadata available; inspect the run for startup/timeout failure.")
    lines += ["", "Host state is unverified here. Inspect this attempt's rollout report and generation/health readback before proposing a repair. "
              "No logs, credentials or host report contents are copied into this issue."]
    body = "\n".join(lines)

    issues = github(f"issues?state=open&labels={LABEL}&per_page=100", paginate=True)
    existing = next((issue for page in issues for issue in page if not issue.get("pull_request")
                     and issue.get("user", {}).get("login") == "github-actions[bot]"
                     and key in (issue.get("body") or "")), None)
    if existing:
        comments = github(f"issues/{existing['number']}/comments?per_page=100", paginate=True)
        if occurrence not in existing["body"] and not any(
            comment.get("user", {}).get("login") == "github-actions[bot]"
            and occurrence in (comment.get("body") or "") for page in comments for comment in page
        ):
            github(f"issues/{existing['number']}/comments", {"body": body})
        return {"outcome": "existing_issue", "issue": existing["html_url"]}

    labels = github("labels?per_page=100", paginate=True)
    if not any(item["name"] == LABEL for page in labels for item in page):
        try:
            github("labels", {"name": LABEL, "color": "d73a4a", "description": "NUC workflow failure investigation in Amp"})
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            # Another revision's reporter may have created it concurrently.
            # Read back an uncertain write; never blindly repeat it.
            labels = github("labels?per_page=100", paginate=True)
            if not any(item["name"] == LABEL for page in labels for item in page):
                raise
    issue = github("issues", {"title": f"NUC failure: {workflow} at {sha[:12]}",
                              "body": f"{key}\n\n{body}", "labels": [LABEL]})
    return {"outcome": "new_issue", "issue": issue["html_url"]}


if __name__ == "__main__":
    result = report_failure(json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text()))
    print(json.dumps(result, sort_keys=True))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a") as summary:
            summary.write(f"NUC failure reporting: {result['outcome']}. {result.get('issue', '')}\n")
