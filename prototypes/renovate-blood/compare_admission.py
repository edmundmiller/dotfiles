#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Compare the Blood replay binary to Python using inert, disposable observations only."""

from copy import deepcopy
from datetime import datetime
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import renovate_admission as python  # noqa: E402

BASE, SHA, SOURCE = "1" * 40, "2" * 40, "3" * 40
BRANCH = f"candidate/{BASE}/{SHA}"
MAIN = "refs/heads/main"
PACKAGE = "packages/callstack-diff"
TYPES = "@types/bun"
LINT = "oxlint-tsgolint"
WORKFLOW = ".github/workflows/renovate-admission.yml"
CI_PATH = ".github/workflows/ci.yml"
CI_QUERY = f"actions/workflows/ci.yml/runs?branch=candidate%2F{BASE}%2F{SHA}&event=push&head_sha={SHA}&per_page=1"
JOBS = "actions/runs/17/attempts/2/jobs?per_page=100"
CHECKS = f"commits/{SHA}/check-runs?per_page=100"
TYPES_QUERY = "pulls?state=open&head=edmundmiller:renovate/callstack-types-patches&per_page=100"
LINT_QUERY = "pulls?state=open&head=edmundmiller:renovate/callstack-tsgolint-patches&per_page=100"
OUTSTANDING = f"git/matching-refs/heads/candidate/{BASE}/"
RUN = dict(id=17, run_attempt=2, head_sha=SHA, head_branch=BRANCH, event="push",
           path=CI_PATH, status="completed", conclusion="success", html_url="https://example.invalid/run/17")
SELECTION = dict(selected=True, base=BASE, source=BASE, pr=None, version="1.4.4", dependency=TYPES)
FILES = ("package.json", "bun.lock", "bun.nix")
PLATFORMS = {f"@oxlint-tsgolint/{os_name}-{cpu}": {"os": os_name, "cpu": cpu}
             for os_name in ("darwin", "linux", "win32") for cpu in ("arm64", "x64")}


def fixtures():
    manifest = {"devDependencies": {TYPES: "1.3.13", LINT: "7.0.2001"}, "scripts": {"test": "never run"}}
    after = deepcopy(manifest)
    after["devDependencies"][TYPES] = "1.4.4"
    digest = "sha512-" + "a" * 86 + "=="
    lock = {
        "workspaces": {"": {"devDependencies": deepcopy(manifest["devDependencies"])}},
        "packages": {
            TYPES: [f"{TYPES}@1.3.13", "", {"dependencies": {"bun-types": "1.3.13"}}, digest],
            "bun-types": ["bun-types@1.3.13", "", {"dependencies": {"@types/node": "*"}}, digest],
            "undici-types": ["undici-types@8.3.0", "", {}, digest],
            LINT: [f"{LINT}@7.0.2001", "", {"optionalDependencies": dict.fromkeys(PLATFORMS, "7.0.2001")}, digest],
            **{name: [f"{name}@7.0.2001", "", meta, digest] for name, meta in PLATFORMS.items()},
        },
    }
    lock_after = json.loads(json.dumps(lock).replace("1.3.13", "1.4.4"))
    lock_after["packages"]["bun-types"][2]["dependencies"]["undici-types"] = "*"
    contents = dict(zip(FILES, (after, lock_after, "# generated fixture\n")))
    tree = dict(changes=[f"{PACKAGE}/{name}" for name in FILES], files={
        name: dict(content=content, regular=True, symlink=False, index_mode="100644", executable=False)
        for name, content in contents.items()
    })
    record = SELECTION | dict(run=7, attempt=1, sha=SHA)
    runs = {CI_QUERY: {"workflow_runs": [RUN]}}
    jobs = [{"name": name, "conclusion": "success"} for name in ("Flake Check (Linux)", "Check Formatting")]
    return dict(
        format="renovate-admission-fixture-v1", now="2024-01-04T00:00:00Z", head=BASE, status="",
        version="1.4.4", selection=deepcopy(SELECTION), record=record, run=7, attempt=1, staged_sha=SHA,
        dispatch=dict(event="workflow_dispatch", ref=MAIN, version="1.4.4"),
        event={"workflow_run": deepcopy(RUN)},
        github=deepcopy({TYPES_QUERY: [], LINT_QUERY: [], OUTSTANDING: [],
                        "": {"permissions": {"push": True}}, JOBS: [{"jobs": jobs}],
                        CHECKS: [{"check_runs": [job | {"app": {"id": 15368}} for job in jobs]}],
                        "actions/runs/7": dict(path=WORKFLOW, head_sha=BASE, head_branch="main", event="workflow_dispatch",
                                               status="completed", conclusion="success", run_attempt=1)}),
        ci_observations={phase: {name: deepcopy(runs) for name in ("first", "again")}
                         for phase in ("preflight", "publish")},
        registry={name: {"time": {"1.4.4": "2024-01-01T00:00:00Z"}} for name in ("@types%2Fbun", "bun-types")},
        manifests={BASE: manifest}, locks={BASE: lock}, remote_refs={MAIN: BASE},
        tree=deepcopy(tree), trees={SHA: deepcopy(tree)}, generated_nix=contents["bun.nix"],
        bundle={name: dict(content=deepcopy(content), regular=True, symlink=False)
                for name, content in (contents | {"selection.json": SELECTION}).items()},
        publisher_artifacts={"7/1": {"record.json": dict(content=deepcopy(record), regular=True, symlink=False)}},
        commit_messages={SHA: "fixture\n\nRenovate-Types-Run: 7/1\n"}, parents={SHA: BASE},
        origin_urls=["https://github.com/edmundmiller/dotfiles.git"], origin_has_push_url=False,
        candidate_checkout={"head": SHA, "status": ""}, ancestry={f"{BASE}/{SHA}": True},
        publish_refs={MAIN: BASE, f"refs/heads/{BRANCH}": SHA}, final_refs={MAIN: BASE},
    )


def scheduled(fixture, lane=TYPES):
    slug, label, version = ("callstack-types-patches", "renovate-types-pilot", "1.4.4") if lane == TYPES else (
        "callstack-tsgolint-patches", "renovate-lint-pilot", "7.0.2002")
    fixture["version"] = None
    fixture["introduced"] = {lane: "2024-01-01T00:00:00Z\n"}
    pr = dict(number=301, created_at="2024-01-02T00:00:00Z", state="open", draft=False, auto_merge=None,
              base={"ref": "main"}, head=dict(ref=f"renovate/{slug}", sha=SOURCE,
                                             repo={"full_name": "edmundmiller/dotfiles"}),
              labels=[{"name": name} for name in (label, "dependencies", "javascript")])
    github = fixture["github"]
    github[TYPES_QUERY if lane == TYPES else LINT_QUERY] = [deepcopy(pr)]
    github["pulls/301"] = pr
    github["pulls/301/files?per_page=100"] = [[{"filename": f"{PACKAGE}/package.json"}]]
    github[f"commits/{SOURCE}/status"] = {"statuses": []}
    manifest = deepcopy(fixture["manifests"][BASE])
    manifest["devDependencies"][lane] = version
    fixture["manifests"][SOURCE] = manifest
    fixture["merge_bases"] = {f"{BASE}/{SOURCE}": BASE}
    if lane == LINT:
        fixture["registry"] |= {name.replace("/", "%2F"): {"time": {version: "2024-01-01T00:00:00Z"}}
                                for name in (LINT, *PLATFORMS)}
        lock = json.loads(json.dumps(fixture["locks"][BASE]).replace("7.0.2001", version))
        fixture["tree"]["files"]["package.json"]["content"] = manifest
        fixture["tree"]["files"]["bun.lock"]["content"] = lock
        fixture["bundle"]["package.json"]["content"] = deepcopy(manifest)
        fixture["bundle"]["bun.lock"]["content"] = deepcopy(lock)
        fixture["trees"][SHA] = deepcopy(fixture["tree"])
    fixture["selection"].update(source=SOURCE, pr=301, dependency=lane, version=version)
    fixture["bundle"]["selection.json"]["content"] = deepcopy(fixture["selection"])
    fixture["publisher_artifacts"]["7/1"]["record.json"]["content"].update(
        source=SOURCE, pr=301, dependency=lane, version=version)
    github["actions/runs/7"]["event"] = "workflow_run"
    return fixture


def write_fixture_file(path, name, content):
    path.write_text(content if name == "bun.nix" else json.dumps(content))


def python_replay(command, f, temporary):
    """Run the unchanged controller with filesystem/tool/transport fixture observations."""
    root = temporary / "python"
    root.mkdir()
    package = root / PACKAGE
    package.mkdir(parents=True)
    tree = f["trees"][SHA] if command == "land" else f["tree"]
    for name, data in tree["files"].items():
        file = package / name
        content = f["manifests"][BASE] if command == "prepare" and name == "package.json" else data["content"]
        write_fixture_file(file, name, content)
        if data["executable"]:
            file.chmod(0o755)
    bundle = root / "bundle"
    bundle.mkdir()
    for name, data in f["bundle"].items():
        if data["symlink"]:
            (bundle / name).symlink_to(package / name)
        else:
            write_fixture_file(bundle / name, name, data["content"])
    run_reads = 0
    remote_main_reads = 0
    current_head = f["head"]

    class FixtureTime(datetime):
        @classmethod
        def now(cls, zone):
            return datetime.fromisoformat(f["now"]).astimezone(zone)

    def run(*args, **options):
        assert args[0] == "curl", args
        return json.dumps(f["registry"][args[-1].split("registry.npmjs.org/")[1]])

    def gh(endpoint, paginate=False):
        nonlocal run_reads
        if endpoint == CI_QUERY:
            phase = "preflight" if run_reads < 2 else "publish"
            read = "again" if run_reads % 2 else "first"
            run_reads += 1
            return deepcopy(f["ci_observations"][phase][read][endpoint])
        return deepcopy(f["github"][endpoint])

    def remote(ref):
        nonlocal remote_main_reads
        if command in ("select", "stage"):
            return f["remote_refs"][ref]
        if command == "land" and ref == MAIN:
            remote_main_reads += 1
            if remote_main_reads == 1:
                return f["remote_refs"][ref]
            if remote_main_reads == 3:
                return f["final_refs"][ref]
        return f["publish_refs"][ref]

    def git(*args):
        nonlocal current_head
        match args:
            case ("rev-parse", "HEAD"):
                return current_head
            case ("status", "--porcelain"):
                return f["candidate_checkout"]["status"] if command == "land" and current_head == SHA else f["status"]
            case ("show", "-s", "--format=%B", sha):
                return f["commit_messages"][sha]
            case ("rev-parse", parents) if parents.endswith("^@"):
                return f["parents"][parents[:-2]]
            case ("show", object_path):
                ref, name = object_path.split(":", 1)
                group = "manifests" if name == f"{PACKAGE}/package.json" else "locks"
                return json.dumps(f[group][current_head if ref == "HEAD" else ref])
            case ("log", "--diff-filter=A", *_):
                return f["introduced"][TYPES].strip()
            case ("log", "-1", *_):
                return f["introduced"][LINT].strip()
            case ("merge-base", "HEAD", source):
                return f["merge_bases"][f"{current_head}/{source}"]
            case ("merge-base", "--is-ancestor", base, sha):
                if not f["ancestry"][f"{base}/{sha}"]:
                    raise subprocess.CalledProcessError(1, args)
                return ""
            case ("diff", "--name-only", _):
                return "\n".join(tree["changes"])
            case ("ls-files", "--stage", path):
                return tree["files"][Path(path).name]["index_mode"] + " fixture"
            case ("config", "--get-all", "remote.origin.url"):
                return "\n".join(f["origin_urls"])
            case ("checkout", "--detach", sha) if sha == SHA:
                current_head = f["candidate_checkout"]["head"]
                return ""
            case ("fetch", "--no-tags", "origin", _) | ("add", "--", *_):
                return ""
            case ("-c", "user.name=Renovate candidate admission", *_):
                current_head = f["staged_sha"]
                return ""
            case _:
                raise AssertionError(args)

    pending_ref = {}

    def effect(argv, **options):
        match argv:
            case ["gh", "run", "download", run, "--repo", "edmundmiller/dotfiles", "--name", name, "--dir", destination]:
                for key, item in f["publisher_artifacts"][f"{run}/{name.removeprefix('types-candidate-')}"].items():
                    path = Path(destination) / key
                    if item["symlink"]:
                        path.symlink_to("absent")
                    else:
                        path.write_text(json.dumps(item["content"]))
            case ["git", "config", "--get-all", "remote.origin.pushurl"]:
                return subprocess.CompletedProcess(argv, 0 if f["origin_has_push_url"] else 1)
            case ["git", "push", "origin", ref_update]:
                sha, target = ref_update.split(":", 1)
                pending_ref[target] = sha  # inert receipt, no real Git call
                return subprocess.CompletedProcess(argv, 0, "", "")
            case ["/inert/bun", "install", "--lockfile-only", "--ignore-scripts"]:
                pass  # the prewritten fixture lock is the offline install observation
            case _:
                raise AssertionError(argv)

    def generated(_tool, target):
        target.write_text(f["generated_nix"])

    def lock_data(raw, _bun):
        return json.loads(raw)

    dispatch = f["dispatch"]
    environment = {"GITHUB_EVENT_NAME": dispatch["event"], "GITHUB_REF": dispatch["ref"], "TYPES_VERSION": dispatch["version"],
                   "GITHUB_RUN_ID": str(f["run"]), "GITHUB_RUN_ATTEMPT": str(f["attempt"]), "TMPDIR": str(temporary)}
    # Never invoke the reference's own subprocesses, and don't expose ambient credentials.
    with (patch.dict(os.environ, environment, clear=True), patch.object(python, "datetime", FixtureTime),
          patch.object(tempfile, "tempdir", str(temporary)),
          patch.object(python.ci, "git", git), patch.object(python.ci, "github", gh),
          patch.object(python.ci, "remote_sha", lambda ref: pending_ref[ref] if ref in pending_ref else remote(ref)),
          patch.object(python, "run", run), patch.object(python.subprocess, "run", effect),
          patch.object(python.subprocess, "check_output", side_effect=AssertionError("unexpected subprocess")),
          patch.object(python, "tools", return_value=Path("/inert")), patch.object(python, "lock_data", lock_data),
          patch.object(python, "generate", generated), patch.object(python.sys, "stderr", io.StringIO())):
        previous = Path.cwd()
        os.chdir(root)
        try:
            if command == "select":
                result = python.select(f["version"])
            elif command == "prepare":
                python.prepare(f["selection"], root / "output")
                result = {name: (root / "output" / name).read_text() for name in (*FILES, "selection.json")}
                result = {name: raw if name == "bun.nix" else json.loads(raw) for name, raw in result.items()}
            elif command == "stage":
                result = python.stage(bundle)
            elif command == "land":
                result = python.land(f["event"])
            elif command == "submit":
                if not python.ci.github("")["permissions"]["push"]:
                    raise ValueError("Candidate credential lacks repository push access")
                result = python.ci.publish("submit", f["record"]["base"], f["record"]["sha"])
            else:
                python.generated_matches(python.tools())
                result = None
            if pending_ref:
                result["wouldPublish"] = result.pop("publishedRef")
            return (0, result, "")
        except (ValueError, KeyError, IndexError, TypeError, OSError, subprocess.SubprocessError) as error:
            return (1, None, f"Renovate admission held: {error}\n")
        finally:
            os.chdir(previous)


def compare(binary, label, command, fixture, expected):
    with tempfile.TemporaryDirectory(dir=HERE / "build", prefix="replay-") as directory:
        temporary = Path(directory)
        path = temporary / "fixture.json"
        path.write_text(json.dumps(fixture))
        run = subprocess.run([binary, "replay", command, str(path)], cwd=temporary,
                             env={}, capture_output=True, text=True, timeout=10, check=False)
        got = (run.returncode, json.loads(run.stdout) if run.stdout else None, run.stderr)
        reference = python_replay(command, fixture, temporary)
        if got != reference or reference != expected:
            raise AssertionError(f"{label}:\nBlood {got!r}\nPython {reference!r}\nExpected {expected!r}")


def ok(output=None):
    return (0, output, "")


def held(reason):
    return (1, None, f"Renovate admission held: {reason}\n")


def scenarios():
    yield "manual select at age boundary", "select", fixtures(), ok(SELECTION)
    f = fixtures()
    f["version"] = None
    yield "no eligible proposal", "select", f, ok({"selected": False})
    f = fixtures()
    f["github"][OUTSTANDING] = [{"ref": "candidate already in flight"}]
    yield "outstanding candidate", "select", f, held("An outstanding candidate already owns this base")
    f = fixtures()
    f["registry"]["bun-types"]["time"]["1.4.4"] = "2024-01-01T00:00:00.000001Z"
    yield "young companion", "select", f, held("bun-types has not passed the three-day stability window")
    for lane, version in ((TYPES, "1.4.4"), (LINT, "7.0.2002")):
        proposal = SELECTION | dict(pr=301, source=SOURCE, dependency=lane, version=version)
        f = scheduled(fixtures(), lane)
        yield f"{lane} select", "select", f, ok(proposal)
        yield f"{lane} stage", "stage", f, ok(proposal | dict(sha=SHA, run=7, attempt=1))
    f = scheduled(fixtures())
    f["github"]["pulls/301"]["created_at"] = "2024-01-01T00:00:00Z"
    yield "existing PR", "select", f, held("Only new, unheld, dedicated @types/bun proposals are eligible")
    f = scheduled(fixtures(), LINT)
    f["github"][f"commits/{SOURCE}/status"]["statuses"] = [{"context": "renovate/artifacts", "state": "failure"}]
    yield "failed Renovate artifacts", "select", f, held("Renovate artifact failure is held")
    f = scheduled(fixtures(), LINT)
    f["registry"]["@oxlint-tsgolint%2Fwin32-x64"]["time"]["7.0.2002"] = "2024-02-01T00:00:00Z"
    yield "young lint platform", "select", f, held("@oxlint-tsgolint/win32-x64 has not passed the three-day stability window")
    f = fixtures()
    yield "isolated preparation", "prepare", f, ok({name: data["content"] for name, data in f["bundle"].items()})
    f = fixtures()
    f["status"] = " M other"
    yield "dirty prepare", "prepare", f, held("Preparation requires the exact clean selected base")
    f = fixtures()
    yield "manual stage", "stage", f, ok(SELECTION | dict(sha=SHA, run=7, attempt=1))
    f = fixtures()
    f["dispatch"]["ref"] = "refs/heads/untrusted"
    yield "untrusted dispatch", "stage", f, held("Manual selection must bind the trusted main dispatch and version")
    f = fixtures()
    f["bundle"]["bun.nix"]["symlink"] = True
    yield "symlink artifact", "stage", f, held("Generation artifact must contain only regular files")
    f = fixtures()
    f["tree"]["files"]["bun.nix"]["executable"] = True
    yield "executable dependency file", "stage", f, held("Executable dependency files are not allowed")
    f = fixtures()
    f["tree"]["changes"].append("unrelated.txt")
    yield "unexpected changed path", "stage", f, held("Candidate changes files outside the callstack dependency lane")
    f = fixtures()
    for item in (f["tree"]["files"], f["bundle"]):
        item["bun.lock"]["content"]["packages"]["undici-types"][0] = "undici-types@8.3.1"
    yield "unrelated lock update", "stage", f, held("Unrelated lock drift is held for @types/bun")
    for name, index, bad in (("@oxlint-tsgolint/darwin-arm64", 2, {"os": "linux", "cpu": "arm64"}),
                             ("@oxlint-tsgolint/linux-x64", 1, "https://invalid.example/dep.tgz"),
                             (LINT, 3, "sha512-invalid==")):
        f = scheduled(fixtures(), LINT)
        for item in (f["tree"]["files"], f["bundle"]):
            item["bun.lock"]["content"]["packages"][name][index] = bad
        yield f"lock entry {name} index {index}", "stage", f, held(f"Unexpected dependency metadata or registry for {name}")
    yield "generator parity", "check-generated", fixtures(), ok()
    f = fixtures()
    f["generated_nix"] = "# different bytes\n"
    yield "generator drift", "check-generated", f, held("bun.nix does not reproduce from the pinned generator")
    result = dict(sha=SHA, base=BASE, branch=BRANCH)
    f = fixtures()
    f["head"] = SHA
    yield "submit plan", "submit", f, ok(result | dict(ci=None, wouldPublish=f"refs/heads/{BRANCH}"))
    f["github"][""]["permissions"]["push"] = False
    yield "missing push permission", "submit", f, held("Candidate credential lacks repository push access")
    success = ok(result | dict(ci=RUN["html_url"], wouldPublish=MAIN))
    yield "manual land plan", "land", fixtures(), success
    yield "scheduled lint land plan", "land", scheduled(fixtures(), LINT), success
    f = fixtures()
    f["commit_messages"][SHA] = "not an admission candidate"
    yield "other candidate", "land", f, ok({"selected": False})
    mutations = [
        (lambda f: f["event"]["workflow_run"].update(head_sha=BASE), "Event does not identify the candidate"),
        (lambda f: f["parents"].update({SHA: f"{BASE}\n{SOURCE}"}), "Invalid types candidate ancestry or provenance"),
        (lambda f: f["commit_messages"].update({SHA: "Renovate-Types-Run: 7/1\nRenovate-Types-Run: 7/1\n"}), "Invalid types candidate ancestry or provenance"),
        (lambda f: f["github"]["actions/runs/7"].update(run_attempt=2), "Candidate publisher is not the successful trusted workflow attempt"),
        (lambda f: f["publisher_artifacts"]["7/1"]["record.json"]["content"].update(sha=BASE), "Publisher record does not bind this candidate and current proposal"),
        (lambda f: f["ci_observations"]["preflight"]["first"][CI_QUERY]["workflow_runs"][0].update(conclusion="failure"), "Latest exact-candidate CI is not successful"),
        (lambda f: f["github"][JOBS][0]["jobs"].pop(), "Required candidate checks are missing or unsuccessful"),
        (lambda f: f["github"][CHECKS][0]["check_runs"][0]["app"].update(id=123), "Missing Actions-provider-bound candidate check"),
        (lambda f: f["ci_observations"]["publish"]["again"][CI_QUERY]["workflow_runs"][0].update(run_attempt=3), "CI changed during inspection; inspect the latest attempt again"),
        (lambda f: f["origin_urls"].append("https://example.invalid/repo"), "origin must name this GitHub repository without a separate push URL"),
        (lambda f: f["publish_refs"].update({f"refs/heads/{BRANCH}": SOURCE}), "Candidate ref no longer identifies the requested SHA"),
        (lambda f: f["final_refs"].update({MAIN: SOURCE}), "Main moved during CI inspection; submit a new candidate"),
    ]
    for mutate, reason in mutations:
        f = fixtures()
        mutate(f)
        yield reason, "land", f, held(reason)


def main():
    binary = Path(sys.argv[1]).resolve() if len(sys.argv) == 2 else HERE / "build/renovate-admission"
    count = 0
    for case in scenarios():
        compare(binary, *case)
        count += 1
    for raw, reason in (("{", "Malformed admission JSON"),
                        ('{"format":"wrong"}', "Unsupported admission fixture format"),
                        ('{"format":"renovate-admission-fixture-v1"}', "Missing admission field 'head'")):
        with tempfile.TemporaryDirectory(dir=HERE / "build", prefix="malformed-") as directory:
            path = Path(directory) / "fixture.json"
            path.write_text(raw)
            run = subprocess.run([binary, "replay", "select", path], env={}, capture_output=True, text=True, timeout=10, check=False)
            if (run.returncode, run.stdout, run.stderr) != (1, "", f"Renovate admission held: {reason}\n"):
                raise AssertionError(run)
    print(f"{count} offline differential cases and 3 malformed/unavailable evidence cases passed")


if __name__ == "__main__":
    main()
