#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Exercise Blood and Python admission against privately created Git fixtures."""

from contextlib import contextmanager, redirect_stderr
from datetime import datetime
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
from unittest.mock import patch

import compare_admission as replay

python = replay.python
HERE = Path(__file__).resolve().parent
BINARY = HERE / "build/renovate-admission"
GIT = shutil.which("git")
ORIGIN = "https://github.com/edmundmiller/dotfiles.git"
FIXTURE_CONFIG = ('''[core]
	repositoryformatversion = 0
	filemode = true
	bare = false
[remote "origin"]
	url = https://github.com/edmundmiller/dotfiles.git
''').encode()
AUTHOR = "Renovate candidate admission"
EMAIL = "renovate@users.noreply.github.com"
CLOCK = "2024-02-01T00:00:00Z"
FILES = replay.FILES
MAIN = replay.MAIN
PACKAGE = replay.PACKAGE


def as_bytes(value):
    return (json.dumps(value, indent=2) + "\n").encode()


def need(condition, message):
    if not condition:
        raise AssertionError(message)


def fail_effect(argv):
    raise AssertionError(f"unexpected fixture process: {argv!r}")


class FixtureGit:
    """Private SHA-1 Git store. No command accepts an external repo or transport."""

    def __init__(self, parent, name):
        self.root = parent / name
        self.root.mkdir(mode=0o700)
        (self.root / "fixture-marker").write_bytes(b"renovate-private-git-fixture-v1\n")
        home = self.root / "fixture-home"
        home.mkdir()
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.env = {
            "HOME": str(home), "PATH": os.defpath, "LC_ALL": "C", "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_ALLOW_PROTOCOL": "", "GIT_TERMINAL_PROMPT": "0",
            "GIT_AUTHOR_DATE": CLOCK, "GIT_COMMITTER_DATE": CLOCK,
            "GIT_AUTHOR_NAME": AUTHOR, "GIT_AUTHOR_EMAIL": EMAIL,
            "GIT_COMMITTER_NAME": AUTHOR, "GIT_COMMITTER_EMAIL": EMAIL,
        }
        self.git("init", "--quiet", "--object-format=sha1", "--initial-branch=main", "--template=")
        (self.repo / ".git" / "config").write_bytes(FIXTURE_CONFIG)
        self.package = self.repo / PACKAGE
        self.package.mkdir(parents=True)
        data = replay.fixtures()
        self.base_files = {
            "package.json": as_bytes(data["manifests"][replay.BASE]),
            "bun.lock": as_bytes(data["locks"][replay.BASE]),
            "bun.nix": b"# trusted baseline\n",
        }
        self.generated = {name: (data["bundle"][name]["content"].encode() if name == "bun.nix"
                                 else as_bytes(data["bundle"][name]["content"])) for name in FILES}
        for name, content in self.base_files.items():
            self.write(name, content)
        self.git("add", "--", PACKAGE)
        self.git("commit", "--quiet", "--no-gpg-sign", "-m", "Trusted dependency fixture")
        self.base = self.git("rev-parse", "HEAD")
        self.checkout(self.base)

    def invoke(self, *args, optional=False):
        # Python controller's process hooks are patched inside the reference run;
        # use only the bound real runner for these explicitly supported Git verbs.
        need(args[0] in {"init", "add", "commit", "commit-tree", "checkout", "rev-parse", "status",
                         "diff", "ls-files", "show", "write-tree", "update-ref", "merge-base", "config", "-c"}, args)
        if args[0] == "-c":
            need(args == ("-c", f"user.name={AUTHOR}", "-c", f"user.email={EMAIL}", "commit", "--no-gpg-sign", "-m", args[-1]), args)
        if args[0] == "config":
            need(args in (("config", "--get-all", "remote.origin.url"), ("config", "--get-all", "remote.origin.pushurl")), args)
        return _run_git([GIT, "-c", f"core.hooksPath={os.devnull}", "-c", "core.fileMode=true",
                         "-c", "core.autocrlf=false", "-c", "commit.gpgsign=false", *args],
                        cwd=self.repo, env=self.env, check=not optional, capture_output=True, timeout=12)

    def git(self, *args):
        return self.invoke(*args).stdout.decode().strip()

    def checkout(self, sha):
        self.git("checkout", "--quiet", "--no-recurse-submodules", "--detach", sha, "--")

    def write(self, filename, content):
        (self.package / filename).write_bytes(content)

    @staticmethod
    def file_observation(path):
        mode = path.lstat().st_mode
        result = {"regular": stat.S_ISREG(mode), "symlink": stat.S_ISLNK(mode), "executable": bool(mode & 0o111)}
        if result["regular"]:
            result["utf8_bytes"] = path.read_bytes().decode()
        return result

    def tree_observation(self):
        changed = self.git("diff", "--no-ext-diff", "--name-only", self.base, "--").splitlines()
        files = {}
        for name in FILES:
            path = self.package / name
            entry = self.file_observation(path)
            entry["index_mode"] = self.git("ls-files", "--stage", "--", f"{PACKAGE}/{name}").split()[0]
            files[name] = entry
        return {"changes": changed, "files": files}

    def baseline(self):
        def raw(name):
            return self.invoke("show", f"{self.base}:{PACKAGE}/{name}").stdout.decode()
        return {"manifest_bytes": {self.base: raw("package.json")}, "lock_bytes": {self.base: raw("bun.lock")}}

    def head(self):
        return {"head": self.git("rev-parse", "HEAD"), "status": self.git("status", "--porcelain")}

    def main_ref(self):
        return self.git("rev-parse", "--verify", MAIN)

    def move_main(self):
        tree = self.git("rev-parse", f"{self.base}^{{tree}}")
        advance = self.git("commit-tree", tree, "-p", self.base, "-m", "Independent main update")
        self.git("update-ref", MAIN, advance, self.base)
        return advance

    def stage_fixture(self, bundle, selection):
        # All writes are fixture setup, not effects of a replay decision.
        for name in FILES:
            self.write(name, (bundle / name).read_bytes())
        tree = self.tree_observation()
        self.git("add", "--", *[f"{PACKAGE}/{name}" for name in FILES])
        message = f"chore(callstack-diff): update {selection['dependency']} to {selection['version']}\n\n"
        message += "Renovate-Types-Run: 7/1\nSource: isolated manual types dispatch"
        self.git("commit", "--quiet", "--no-gpg-sign", "-m", message)
        return tree, self.git("rev-parse", "HEAD")

    def candidate(self, sha, fault):
        if fault in ("wrong parent", "unexpected path", "executable mode", "swapped publisher bytes", "changed committed lock"):
            if fault == "unexpected path":
                (self.repo / "outside.txt").write_bytes(b"not in the dependency lane\n")
                self.git("add", "--", "outside.txt")
            if fault == "executable mode":
                (self.package / "bun.nix").chmod(0o755)
                self.git("add", "--", f"{PACKAGE}/bun.nix")
            if fault == "changed committed lock":
                self.write("bun.lock", self.generated["bun.lock"].replace(b"undici-types@8.3.0", b"undici-types@8.3.1"))
                self.git("add", "--", f"{PACKAGE}/bun.lock")
            tree = self.git("write-tree")
            message = self.git("show", "-s", "--format=%B", sha)
            if fault == "swapped publisher bytes":
                message += "\n\nDifferent candidate with identical tree"
            parent = sha if fault == "wrong parent" else self.base
            sha = self.git("commit-tree", tree, "-p", parent, "-m", message)
        branch = f"candidate/{self.base}/{sha}"
        self.git("update-ref", f"refs/heads/{branch}", sha)
        # Conflicting modified bytes have been anchored in a commit; use a fresh
        # checkout of that commit so Git supplies its own file/mode observations.
        self.checkout(sha)
        self.checkout(self.base)
        return sha, branch


# Bound before installing any reference-tool doubles. Only fixed Git commands
# above or explicitly allowlisted reference Git calls can reach this runner.
_run_git = subprocess.run


def evidence(repo):
    f = replay.fixtures()
    return {"format": f["format"], "now": f["now"], "registry": f["registry"], "dispatch": f["dispatch"],
            "version": f["version"], "github": {replay.TYPES_QUERY: [], replay.LINT_QUERY: [],
                f"git/matching-refs/heads/candidate/{repo.base}/": [], "": {"permissions": {"push": True}}},
            "remote_refs": {MAIN: repo.main_ref()}, **repo.head(), **repo.baseline()}


def selection_for(repo):
    return replay.SELECTION | {"base": repo.base, "source": repo.base}


def add_ci_evidence(f, repo, sha, branch, fault):
    run = replay.RUN | {"head_sha": sha, "head_branch": branch}
    endpoint = f"actions/workflows/ci.yml/runs?branch={branch.replace('/', '%2F')}&event=push&head_sha={sha}&per_page=1"
    f["event"] = {"workflow_run": run}
    f["github"].update({
        "actions/runs/7": replay.fixtures()["github"]["actions/runs/7"] | {"head_sha": repo.base},
        replay.JOBS: replay.fixtures()["github"][replay.JOBS],
        f"commits/{sha}/check-runs?per_page=100": replay.fixtures()["github"][replay.CHECKS],
    })
    f["ci_observations"] = {phase: {key: {endpoint: {"workflow_runs": [dict(run)]}}
                                    for key in ("first", "again")} for phase in ("preflight", "publish")}
    if fault == "stale attempt":
        f["ci_observations"]["publish"]["again"][endpoint]["workflow_runs"][0].update(
            run_attempt=3, status="in_progress", conclusion=None)
    return endpoint


def run_blood(repo, command, data):
    request = repo.root / "observation.json"
    request.write_bytes(as_bytes(data))
    before = repo.head(), repo.main_ref()
    result = subprocess.run([BINARY, "replay", command, request], cwd=repo.repo, env={},
                            capture_output=True, text=True, timeout=8, check=False)
    need(before == (repo.head(), repo.main_ref()), "replay changed HEAD, worktree status, or main")
    return result.returncode, json.loads(result.stdout) if result.stdout else None, result.stderr


@contextmanager
def reference_effects(repo, f, *, endpoint=None, publisher_path=None, fault=None):
    """Reference uses its own controller and real Git/files; I/O replacements are inert."""
    reads = 0
    sink = {}
    moved = []

    class FixtureTime(datetime):
        @classmethod
        def now(cls, zone):
            return datetime.fromisoformat(f["now"]).astimezone(zone)

    def github(key, paginate=False):
        nonlocal reads
        if endpoint is not None and key == endpoint:
            phase = "preflight" if reads < 2 else "publish"
            observation = "again" if reads % 2 else "first"
            reads += 1
            if fault == "moving main" and reads == 4:
                moved.append(repo.move_main())
            return f["ci_observations"][phase][observation][endpoint]
        return f["github"][key]

    def git(*argv):
        if argv[:3] == ("fetch", "--no-tags", "origin"):
            requested = argv[3]
            if requested == "refs/heads/main:refs/remotes/origin/main":
                repo.main_ref()  # don't contact origin or modify tracking refs
            else:
                need(len(requested) == 40 and repo.git("rev-parse", "--verify", f"{requested}^{{commit}}") == requested,
                     "nonexistent exact candidate")
            return ""
        if argv[:2] == ("checkout", "--detach"):
            repo.checkout(argv[2])
            return ""
        return repo.git(*argv)

    def registry(*argv, **options):
        need(argv[0] == "curl" and argv[-1].startswith("https://registry.npmjs.org/"), argv)
        return json.dumps(f["registry"][argv[-1].rsplit("/", 1)[1]])

    def generate(_binary, destination):
        need((repo.package / "bun.lock").read_bytes() == repo.generated["bun.lock"], "fake generator got unexpected lock bytes")
        destination.write_bytes(repo.generated["bun.nix"])

    def subprocess_fixture(argv, **options):
        match argv:
            case ["/fixture/bin/bun", "install", "--lockfile-only", "--ignore-scripts"]:
                need(options["cwd"] == Path(PACKAGE), "install cwd")
                repo.write("bun.lock", repo.generated["bun.lock"])
            case ["gh", "run", "download", "7", "--repo", "edmundmiller/dotfiles", "--name", "types-candidate-1", "--dir", directory]:
                need(publisher_path is not None, "missing publisher artifact")
                shutil.copyfile(publisher_path, Path(directory) / "record.json")
            case ["git", "config", "--get-all", "remote.origin.pushurl"]:
                return repo.invoke(*argv[1:], optional=True)
            case ["git", "push", "origin", update]:
                sha, ref = update.split(":", 1)
                need(not sink and ref.startswith("refs/heads/"), argv)
                sink[ref] = sha  # in-memory sink, no Git command or ref write
                return subprocess.CompletedProcess(argv, 0, "", "")
            case _:
                return fail_effect(argv)

    env = {"GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_REF": MAIN, "TYPES_VERSION": "1.4.4",
           "GITHUB_RUN_ID": "7", "GITHUB_RUN_ATTEMPT": "1"}
    original = Path.cwd()
    os.chdir(repo.repo)
    try:
        with (patch.dict(os.environ, env, clear=True), patch.object(tempfile, "tempdir", str(repo.root)),
              patch.object(python, "datetime", FixtureTime), patch.object(python, "tools", return_value=Path("/fixture/bin")),
              patch.object(python, "lock_data", side_effect=lambda raw, _: json.loads(raw)),
              patch.object(python, "generate", generate), patch.object(python, "run", registry),
              patch.object(python.ci, "github", github), patch.object(python.ci, "git", git),
              patch.object(python.ci, "remote_sha", side_effect=lambda ref: sink.get(ref) or repo.git("rev-parse", "--verify", ref)),
              patch.object(python.subprocess, "run", subprocess_fixture),
              patch.object(python.subprocess, "check_output", side_effect=fail_effect),
              redirect_stderr(io.StringIO())):
            yield sink, moved
    finally:
        os.chdir(original)


def reference_result(action):
    try:
        value = action()
        if value and "publishedRef" in value:
            value["wouldPublish"] = value.pop("publishedRef")
        return replay.ok(value)
    except (ValueError, KeyError, IndexError, TypeError, OSError, subprocess.SubprocessError) as error:
        return replay.held(str(error))


def observe_bundle(bundle):
    return {path.name: FixtureGit.file_observation(path) for path in sorted(bundle.iterdir())}


def prepare_cases(parent):
    production = FixtureGit(parent, "prepare-python")
    blood = FixtureGit(parent, "prepare-blood")
    f = evidence(production)
    reference_bundle = production.root / "bundle"
    with reference_effects(production, f):
        selection = python.select(f["version"])
        python.prepare(selection, reference_bundle)
    expected = selection_for(blood)
    f = evidence(blood)
    need(run_blood(blood, "select", f) == replay.ok(expected) and selection == expected, "select parity")
    # Independent fixture generation; the Blood verdict never feeds a write.
    for name in ("package.json", "bun.lock"):
        blood.write(name, blood.generated[name])
    f.update(selection=expected, tree=blood.tree_observation(), generated_nix=blood.generated["bun.nix"].decode())
    bundle = blood.root / "bundle"
    bundle.mkdir()
    for name in FILES:
        data = blood.generated[name] if name == "bun.nix" else (blood.package / name).read_bytes()
        (bundle / name).write_bytes(data)
        need(data == (reference_bundle / name).read_bytes(), f"prepare raw {name} parity")
    (bundle / "selection.json").write_bytes(json.dumps(expected).encode())
    need((bundle / "selection.json").read_bytes() == (reference_bundle / "selection.json").read_bytes(), "selection bytes parity")
    logical = {name: json.loads((reference_bundle / name).read_bytes()) for name in ("selection.json", "package.json", "bun.lock")}
    logical["bun.nix"] = blood.generated["bun.nix"].decode()
    need(run_blood(blood, "prepare", f) == replay.ok(logical), "prepare parity")
    return reference_bundle, bundle


def stage_case(repo, bundle, side, fault):
    f = evidence(repo)
    record = selection_for(repo)
    if fault == "swapped generator bytes":
        (bundle / "bun.nix").write_bytes(repo.generated["bun.nix"].replace(b"\n", b"\r\n"))
    if fault == "changed manifest bytes":
        (bundle / "package.json").write_bytes(repo.generated["package.json"].replace(b"never run", b"modified script"))
    if fault == "changed lock bytes":
        (bundle / "bun.lock").write_bytes(repo.generated["bun.lock"].replace(b"undici-types@8.3.0", b"undici-types@8.3.1"))
    if side == "python":
        with reference_effects(repo, f):
            return reference_result(lambda: python.stage(bundle))
    tree, sha = repo.stage_fixture(bundle, record)
    # A second negative case: preserve meaning but replace the bytes between
    # materialization and validating the artifact-to-tree binding.
    if fault == "artifact restyled after copy":
        lock = bundle / "bun.lock"
        lock.write_bytes(json.dumps(json.loads(lock.read_bytes()), separators=(",", ":")).encode())
    f.update(tree=tree, bundle=observe_bundle(bundle), staged_sha=sha, run=7, attempt=1,
             generated_nix=repo.generated["bun.nix"].decode())
    return run_blood(repo, "stage", f)


def submit_case(repo, side):
    f = evidence(repo)
    sha = repo.git("rev-parse", "HEAD")
    branch = f"candidate/{repo.base}/{sha}"
    target = f"refs/heads/{branch}"
    expected = replay.ok({"sha": sha, "base": repo.base, "branch": branch, "wouldPublish": target, "ci": None})
    if side == "python":
        with reference_effects(repo, f) as (sink, _):
            result = reference_result(lambda: python.ci.publish("submit", repo.base, sha))
            need(sink == {target: sha}, "incorrect inert candidate receipt")
    else:
        f.update(record={"base": repo.base, "sha": sha}, ancestry={f"{repo.base}/{sha}": True},
                 origin_urls=repo.git("config", "--get-all", "remote.origin.url").splitlines(),
                 origin_has_push_url=repo.invoke("config", "--get-all", "remote.origin.pushurl", optional=True).returncode != 1,
                 publish_refs={MAIN: repo.main_ref()})
        f["ancestry"][f"{repo.base}/{sha}"] = repo.invoke("merge-base", "--is-ancestor", repo.base, sha, optional=True).returncode == 0
        result = run_blood(repo, "submit", f)
    need(result == expected, ("submit", result, expected))
    need(repo.invoke("rev-parse", "--verify", target, optional=True).returncode != 0,
         "an inert submit created a real ref")


def forge_positive_landing(f, repo, sha, branch):
    """Claim all local gates passed, even for a negative fixture."""
    data = replay.fixtures()
    record = selection_for(repo) | {"run": 7, "attempt": 1, "sha": sha}
    f.update(head=sha, status="", candidate_checkout={"head": sha, "status": ""},
             parents={sha: repo.base}, commit_messages={sha: "Renovate-Types-Run: 7/1\n"},
             ancestry={f"{repo.base}/{sha}": True}, trees={sha: data["tree"]},
             publisher_artifacts={"7/1": {"record.json": {"regular": True, "symlink": False, "content": record}}},
             remote_refs={MAIN: repo.base}, publish_refs={MAIN: repo.base, f"refs/heads/{branch}": sha},
             final_refs={MAIN: repo.base}, origin_urls=[ORIGIN], origin_has_push_url=False,
             manifests={repo.base: data["manifests"][replay.BASE]}, locks={repo.base: data["locks"][replay.BASE]})
    return f


def observe_fixture_land(repo, f):
    (repo.root / "network.json").write_bytes(as_bytes(f))
    before = repo.head(), repo.main_ref(), (repo.repo / ".git" / "index").read_bytes()
    result = subprocess.run([BINARY, "observe-fixture-land"], cwd=repo.root, env={},
                            capture_output=True, text=True, timeout=20, check=False)
    need(before == (repo.head(), repo.main_ref(), (repo.repo / ".git" / "index").read_bytes()),
         "Blood observer changed HEAD, checkout, index, or main")
    return result.returncode, json.loads(result.stdout) if result.stdout else None, result.stderr


def land_case(repo, original, side, fault):
    sha, branch = repo.candidate(original, fault)
    f = evidence(repo)
    endpoint = add_ci_evidence(f, repo, sha, branch, fault)
    publisher = repo.root / "record.json"
    publisher.write_bytes(as_bytes(selection_for(repo) | {"run": 7, "attempt": 1,
        "sha": original if fault == "swapped publisher bytes" else sha}))
    expected_target = {MAIN: sha} if fault == "green" else {}
    if side == "python":
        with reference_effects(repo, f, endpoint=endpoint, publisher_path=publisher, fault=fault) as (sink, moved):
            result = reference_result(lambda: python.land(f["event"]))
            need(sink == expected_target, f"unexpected inert sink {sink}")
            need(repo.main_ref() == (moved[0] if moved else repo.base), "reference changed main outside fixture race")
            return result
    repo.checkout(sha)
    if fault != "moving main":
        network = {key: f[key] for key in ("event", "github", "registry", "now", "ci_observations")}
        actual = observe_fixture_land(repo, network)
        if fault in ("wrong parent", "unexpected path", "executable mode", "swapped publisher bytes", "changed committed lock"):
            forged = forge_positive_landing(f, repo, sha, branch)
            replay_verdict = run_blood(repo, "land", forged)
            need(replay_verdict[0] == 0 and replay_verdict[1]["wouldPublish"] == MAIN,
                 "forged assertions did not isolate the claimed gates")
            need(observe_fixture_land(repo, forged) == actual and actual[0] == 1,
                 (fault, "JSON overrode an observed Git or artifact fact", actual))
        if fault == "green":
            forged = forge_positive_landing(f, repo, sha, branch)
            repo.move_main()
            need(observe_fixture_land(repo, forged) ==
                 replay.held("Main moved; regenerate on the next Renovate run"), "JSON overrode the actual main ref")
            repo.checkout(repo.base)
            need(observe_fixture_land(repo, forged) == replay.held("Event does not identify the candidate"),
                 "JSON overrode actual HEAD")
            repo.checkout(sha)
            config = repo.repo / ".git" / "config"
            config.write_bytes(FIXTURE_CONFIG + b"[include]\n\tpath = forbidden-fixture-config\n")
            try:
                need(observe_fixture_land(repo, forged) == replay.held("Refusing Git outside the private fixture layout"),
                     "observer accepted custom Git configuration")
            finally:
                config.write_bytes(FIXTURE_CONFIG)
        return actual
    f.update(commit_messages={sha: repo.invoke("show", "-s", "--format=%B", sha).stdout.decode()},
             parents={sha: repo.git("rev-parse", f"{sha}^@")},
             publisher_artifacts={"7/1": {"record.json": repo.file_observation(publisher)}},
             trees={sha: repo.tree_observation()}, candidate_checkout=repo.head(),
             origin_urls=repo.git("config", "--get-all", "remote.origin.url").splitlines(),
             origin_has_push_url=repo.invoke("config", "--get-all", "remote.origin.pushurl", optional=True).returncode != 1)
    f["ancestry"] = {f"{repo.base}/{sha}": repo.invoke("merge-base", "--is-ancestor", repo.base, sha, optional=True).returncode == 0}
    candidate_ref = f"refs/heads/{branch}"
    f["publish_refs"] = {MAIN: repo.main_ref(), candidate_ref: repo.git("rev-parse", "--verify", candidate_ref)}
    advanced = repo.move_main() if fault == "moving main" else repo.base
    f["final_refs"] = {MAIN: repo.main_ref()}
    result = run_blood(repo, "land", f)
    need(repo.main_ref() == advanced, "Blood replay changed actual fixture main")
    return result


def main():
    needs = (("green", None),
             ("swapped generator bytes", "bun.nix does not reproduce from the pinned generator"),
             ("changed manifest bytes", "Not an allowed @types/bun update"),
             ("changed lock bytes", "Unrelated lock drift is held for @types/bun"),
             ("swapped publisher bytes", "Publisher record does not bind this candidate and current proposal"),
             ("wrong parent", "Invalid types candidate ancestry or provenance"),
             ("changed committed lock", "Unrelated lock drift is held for @types/bun"),
             ("unexpected path", "Candidate changes files outside the callstack dependency lane"),
             ("executable mode", "Executable dependency files are not allowed"),
             ("stale attempt", "CI changed during inspection; inspect the latest attempt again"),
             ("moving main", "Main moved during CI inspection; submit a new candidate"))
    with tempfile.TemporaryDirectory(dir=HERE / "build", prefix="git-e2e-") as directory:
        root = Path(directory)
        bundles = prepare_cases(root)
        for index, (fault, diagnostic) in enumerate(needs):
            staged = []
            repos = []
            for sub, side in enumerate(("python", "blood")):
                repo = FixtureGit(root, f"{index}-{side}")
                repos.append(repo)
                bundle = repo.root / "bundle"
                shutil.copytree(bundles[sub], bundle)
                staged.append(stage_case(repo, bundle, side, fault))
            need(staged[0] == staged[1], (fault, staged))
            if fault in ("swapped generator bytes", "changed manifest bytes", "changed lock bytes"):
                need(staged[0] == replay.held(diagnostic), staged)
                continue
            stage = staged[0][1]
            need(staged[0][0] == 0 and stage["sha"] == repos[0].head()["head"] == repos[1].head()["head"], staged)
            if fault == "green":
                for repo, side in zip(repos, ("python", "blood")):
                    submit_case(repo, side)
            verdicts = [land_case(repo, repo.head()["head"], side, fault) for repo, side in zip(repos, ("python", "blood"))]
            if diagnostic:
                expected = replay.held(diagnostic)
            else:
                expected = replay.ok({"sha": stage["sha"], "base": stage["base"], "wouldPublish": MAIN,
                    "branch": f"candidate/{stage['base']}/{stage['sha']}", "ci": replay.RUN["html_url"]})
            need(verdicts == [expected, expected], (fault, verdicts, expected))
        repo = FixtureGit(root, "stage-byte-swap")
        bundle = repo.root / "bundle"
        shutil.copytree(bundles[1], bundle)
        need(stage_case(repo, bundle, "blood", "artifact restyled after copy") ==
             replay.held("Staged bytes do not match the generation artifact"), "byte binding accepted normalized JSON")
    print(f"{len(needs)} disposable Git differential scenarios, 7 forged-local-evidence checks, "
          "1 unsafe-layout refusal, and 1 exact byte-binding mutation passed")


if __name__ == "__main__":
    main()
