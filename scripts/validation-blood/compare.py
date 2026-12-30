"""Compare public behavior with the independent, unchanged Python validator."""
import errno
import json
import os
import platform
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ORACLE = ROOT / "scripts/validation.py"
BINARY = Path(os.environ.get("BLOOD_VALIDATION_BINARY", HERE / "build/validation")).resolve()


def clean_env(**overrides):
    # Fixtures do not use host Git configuration, credentials, or CI cache.
    env = {
        k: v for k, v in os.environ.items()
        if not k.startswith("GIT_") and k not in (
            "NIX_GITHUB_TOKEN", "CI_CHECK_CACHE_DIR", "VALIDATION_BASE",
            "GITHUB_PAT", "GH_TOKEN", "GITHUB_TOKEN",
        )
    }
    return env | {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null"} | overrides


def compare(root, args, expected=0, env=None, plan=True, caller=None):
    env = (clean_env() if env is None else env) | {"DOTFILES_VALIDATION_ROOT": str(root)}
    oracle = [sys.executable, "-B", str(root / "scripts/validation.py")]
    tail = (["--plan"] if plan else []) + args
    reference, candidate = [
        subprocess.run(cmd + tail, cwd=caller or root, env=env, text=True,
                       capture_output=True, timeout=30)
        for cmd in (oracle, [str(BINARY)])
    ]
    assert reference.returncode == expected, (args, reference)
    assert candidate.returncode == expected, (args, reference, candidate)
    assert reference.stderr == candidate.stderr, (args, reference.stderr, candidate.stderr)
    if expected == 0 and plan and "--help" not in args:
        result = json.loads(candidate.stdout)
        assert json.loads(reference.stdout) == result, (args, reference.stdout, candidate.stdout)
        return result
    assert reference.stdout == candidate.stdout, (args, reference.stdout, candidate.stdout)
    return None


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root, env=clean_env(), text=True).strip()


def write(root, name, text):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def planner_cases(root):
    git(root, "init", "-q")
    git(root, "config", "user.name", "Validation differential fixture")
    git(root, "config", "user.email", "validation@example.invalid")
    write(root, "scripts/validation.py", ORACLE.read_text())
    write(root, ".gitignore", "ignored/\n")
    write(root, "hosts/nuc/README.MD", "old\n")
    write(root, "packages/callstack-diff/unit", "old\n")
    for package, dep in [("pi-first", {}), ("pi-middle", {"peerDependencies": {"@test/first": "*"}}),
                         ("pi-last", {"optionalDependencies": {"@test/middle": "*"}})]:
        write(root, f"packages/pi-packages/{package}/package.json",
              json.dumps({"name": f"@test/{package[3:]}", **dep}))
    git(root, "add", ".")
    git(root, "commit", "-qm", "baseline")
    base = git(root, "rev-parse", "HEAD")
    git(root, "update-ref", "refs/remotes/origin/main", base)
    write(root, "hosts/nuc/README.MD", "changed\n")
    git(root, "mv", "packages/callstack-diff/unit", "packages/callstack-diff/renamed")
    git(root, "commit", "-qm", "rename")
    write(root, "packages/pi-packages/pi-first/staged.ts", "staged\n")
    git(root, "add", "packages/pi-packages/pi-first/staged.ts")
    write(root, "packages/pi-packages/pi-first/untracked\nspace é.ts", "untracked\n")
    write(root, "packages/pi-packages/pi-firstish/stray.ts", "stray\n")
    write(root, "ignored/state", "ignore\n")
    write(root, "bin/hey.d/check", "dirty\n")
    result = compare(root, ["packages/pi-packages/pi-first/../pi-first"])
    assert result["packages"] == ["pi-first", "pi-last", "pi-middle"]
    assert result["files"] == ["packages/pi-packages/pi-first/staged.ts",
                              "packages/pi-packages/pi-first/untracked\nspace é.ts"]
    result = compare(root, ["packages/callstack-diff"])
    assert result["deferred_checks"] == ["callstack-diff"]
    assert result["files"] == ["packages/callstack-diff/renamed", "packages/callstack-diff/unit"]
    compare(root, ["--package-builds", "packages/callstack-diff/renamed"])
    compare(root, ["--packages-only", "--package=pi-middle"])
    for path in ("packages/package-harness/blood/src/app.blood",
                 "packages/hey/oracle/agent-run", "prototypes/hey-blood/default.nix",
                 "prototypes/hey-blood/agent-run/receipt_help.blood",
                 "prototypes/hey-blood/build-agent-run", "prototypes/hey-blood/verify-agent-run.py"):
        write(root, path, "changed\n")
        compare(root, [path])
    compare(root, ["--package", "z", "--package", "a"], 1)
    compare(root, ["--ci", "--platform=hosts-vm", "hosts"], env=clean_env(VALIDATION_BASE=base))
    write(root, "hosts/nuc/test.nix", "test\n")
    compare(root, ["--ci", "--platform", "hosts-vm", "hosts"], env=clean_env(VALIDATION_BASE=base))
    compare(root, ["--ci"], env=clean_env(VALIDATION_BASE="000000"))
    compare(root, ["--full"])
    compare(root, ["--base-ref", "does-not-exist"], 1)
    compare(root, ["--head-ref", base, "packages/callstack-diff"])
    compare(root, ["--full", "."], 2)
    compare(root, ["--platform", "bad"], 2)
    compare(root, ["--hygiene"], 2)
    compare(root, ["../other"], 1)
    compare(root, ["--help"], plan=False)
    compare(root, ["--plan", "--invalid", "--second-invalid"], 2, plan=False)
    compare(root, ["--platform", "\"weird'"], 2)
    compare(root, ["--bad", "--help"], plan=False)
    compare(root, ["-hx"], plan=False)
    compare(root, ["-h=extra"], 2, plan=False)
    compare(root, ["--plan", "-42"], plan=False)
    compare(root, ["packages/callstack-diff"], caller=root.parent)
    other = root.parent / "other-checkout"
    other.mkdir()
    git(other, "init", "-q")
    compare(root, ["packages/callstack-diff"], caller=other)
    compare(root, ["--base-ref"], 2)
    compare(root, ["--base=" + base, "--platfo=darwin"])
    compare(root, ["--pack"], 2)
    if sys.version_info[:2] == (3, 14):
        compare(root, ["--help", "--pack=2"], plan=False)
        compare(root, ["--platform", "--pack"], 2)
    else:
        print("Skipped mixed invalid/help precedence comparison: requires Nix-pinned CPython 3.14.")
    compare(root, ["--full=1"], 2)
    for suite, path in (("darwin", "hosts/mactraitorpro"), ("nixos", "hosts/nuc"), ("services-vm", "modules/services")):
        skipped = compare(root, ["--ci", f"--platform={suite}", path], env=clean_env(VALIDATION_BASE=base))
        if suite != "nixos":
            assert skipped["platform"] is None
    write(root, "modules/services/demo/default.nix", "{}\n")
    result = compare(root, ["--ci", "--platform=services-vm", "modules/services"], env=clean_env(VALIDATION_BASE=base))
    assert result["checks"] == ["vm-services-gatus-vm-test"]
    result = compare(root, ["--ci", "--platform=darwin", "modules/services"], env=clean_env(VALIDATION_BASE=base))
    assert result["platform"] == "darwin"
    write(root, "packages/pi-packages/pi-first/package.json", "deleted next\n")
    (root / "packages/pi-packages/pi-first/package.json").unlink()
    result = compare(root, ["packages/pi-packages/pi-first/package.json"])
    assert result["packages"] == ["pi-last", "pi-middle"]


def git_path_encoding_cases(root):
    git(root, "init", "-q")
    git(root, "config", "user.name", "Validation path fixture")
    git(root, "config", "user.email", "validation@example.invalid")
    write(root, "scripts/validation.py", ORACLE.read_text())
    git(root, "add", ".")
    git(root, "commit", "-qm", "path fixture baseline")

    valid = "literal-\ufffd.txt"
    write(root, valid, "literal replacement character\n")
    result = compare(root, [valid])
    assert result["files"] == [valid]
    git(root, "add", valid)
    blob = git(root, "rev-parse", f":{valid}").encode()

    # Feed Git bytes directly: APFS may refuse to create the malformed name,
    # but its Git index can still represent a name made on another filesystem.
    malformed = b"literal-\xff.txt"
    env = clean_env(TMPDIR=str(root.parent), DOTFILES_VALIDATION_ROOT=str(root))
    subprocess.run(["git", "update-index", "-z", "--index-info"], cwd=root, env=env,
                   input=b"100644 " + blob + b"\t" + malformed + b"\0", check=True, timeout=10)
    listed = subprocess.check_output(["git", "ls-files", "-z"], cwd=root, env=env, timeout=10).split(b"\0")
    assert valid.encode() in listed and malformed in listed
    reference = subprocess.check_output([sys.executable, "-B", str(root / "scripts/validation.py"), "--full", "--plan"],
                                        cwd=root, env=env, text=True, timeout=10)
    assert set(json.loads(reference)["files"]) == {valid, os.fsdecode(malformed), "scripts/validation.py"}
    candidate = subprocess.run([str(BINARY), "--full", "--plan"], cwd=root, env=env, capture_output=True, text=True, timeout=10)
    assert (candidate.returncode, candidate.stdout, candidate.stderr) == (
        1, "", "Validation failed: Git path output contains unsupported non-UTF-8 bytes.\n",
    )
    malformed_scope = subprocess.run([str(BINARY), "--plan", malformed], cwd=root, env=env, capture_output=True, text=True, timeout=10)
    assert (malformed_scope.returncode, malformed_scope.stdout, malformed_scope.stderr) == (
        1, "", "Validation failed: Validation argument contains unsupported non-UTF-8 bytes.\n",
    )
    assert not list(root.parent.glob("validation-git-paths*"))


TOOL = r'''import json, os, pathlib, stat, subprocess, sys
name = pathlib.Path(sys.argv[0]).name
args = sys.argv[1:]
root = pathlib.Path(os.environ["FIXTURE_ROOT"])
cwd = pathlib.Path.cwd()
assert (cwd == root if name == "gh" else cwd != root and root not in cwd.parents), cwd
mode = os.environ.get("FIXTURE_MODE", "success")
with open(os.environ["FIXTURE_LOG"], "a") as log:
    log.write(json.dumps([name, args, cwd.name if cwd.name.startswith(("pi-", ".flue", "flue-", "pi-packages")) else "snapshot" if name != "gh" else "source"]) + "\n")
if name == "gh":
    sys.exit(1)
if name == "nix":
    if ".#pre-commit-config" in args:
        print("/nix/store/fixture-pre-commit-config")
    elif "builtins.currentSystem" in args:
        print("aarch64-darwin")
    elif "--print-out-paths" in args:
        for arg in args:
            if arg.startswith(".#checks."):
                print("/nix/store/" + "0" * 32 + "-" + arg.split(".")[-1])
    if mode == "nix-failure" and "--keep-going" in args:
        sys.exit(17)
if name == "prek":
    assert (cwd / "flake.nix").read_text() == "worktree version\n"
    assert not (cwd / "ignored/state").exists()
    assert (cwd / "dangling").is_symlink()
    if mode in ("metadata", "no-python-metadata"):
        data = cwd / "meta-data"
        assert data.stat().st_mode & 0o777 == 0o641
        assert data.stat().st_mtime_ns == 1_700_000_000_123_456_789
        assert os.readlink(cwd / "relative") == "meta-data"
        if os.environ.get("FIXTURE_EXPECT_XATTR") == "yes":
            assert os.getxattr(data, "user.validation-fixture") == b"preserved"
        if os.environ.get("FIXTURE_EXPECT_XATTR") == "darwin-omit":
            listing = subprocess.check_output(["/usr/bin/xattr", str(data)], text=True)
            assert "org.dotfiles.validation-fixture" not in listing.splitlines()
        if os.environ.get("FIXTURE_EXPECT_FLAGS") == "yes":
            assert data.stat().st_flags & stat.UF_NODUMP
    if mode == "special-bits":
        assert (cwd / "flake.nix").stat().st_mode & 0o7777 == 0o755
    if mode == "snapshot-mutation":
        (cwd / "flake.nix").write_text("formatter wrote here\n")
    if mode == "source-mutation":
        (root / "flake.nix").write_text("editor wrote here\n")
if name == "bun" and mode == "dependency-failure" and args[0] == "install":
    sys.exit(22)
if name == "npm" and mode == "flue-failure":
    sys.exit(23)
'''


def execution_fixture(root):
    root.mkdir()
    git(root, "init", "-q")
    git(root, "config", "user.name", "Validation differential fixture")
    git(root, "config", "user.email", "validation@example.invalid")
    for name, body in {
        "scripts/validation.py": ORACLE.read_text(),
        "scripts/ci_check_cache.py": (
            "import json, os, sys\n"
            "with open(os.environ['FIXTURE_LOG'], 'a') as log:\n"
            "    log.write(json.dumps(['cache', sys.argv[1:], 'snapshot']) + '\\n')\n"
        ),
        ".gitignore": "ignored/\n",
        "bin/check-agent-context-layout": "#!/bin/bash\nexit 0\n",
        "bin/lint-ts-architecture": "#!/bin/bash\nexit 0\n",
        "flake.nix": "index version\n",
        "packages/pi-packages/pi-demo/package.json": json.dumps({
            "name": "@test/demo", "scripts": {"test": "test", "typecheck": "check"},
        }),
        "packages/pi-packages/pi-demo/demo.ts": "before\n",
        "packages/flue-evlog/package.json": "{}\n",
        ".flue/package.json": "{}\n",
    }.items():
        write(root, name, body)
    git(root, "add", ".")
    git(root, "commit", "-qm", "execution baseline")
    write(root, "flake.nix", "worktree version\n")
    write(root, "packages/pi-packages/pi-demo/demo.ts", "after\n")
    write(root, "packages/flue-evlog/after.ts", "after\n")
    write(root, "ignored/state", "not input\n")
    (root / "dangling").symlink_to("missing")


def execute_case(root, mode, args, expected, compare_logs=True):
    tools = root.parent / "tools"
    if not tools.exists():
        tools.mkdir()
        for name in ("git", "bash", "uname"):
            (tools / name).symlink_to(Path(shutil.which(name)).resolve())
        (tools / "python3").symlink_to(Path(sys.executable).resolve())
        for name in ("gh", "nix", "prek", "npm", "bun"):
            write(tools, name, "#!" + sys.executable + "\n" + TOOL)
            (tools / name).chmod(0o755)
    log = tools / "calls.jsonl"
    index = tools / "caller-index"
    index.write_text("not a Git index\n")
    env = clean_env(PATH=str(tools), FIXTURE_LOG=str(log), FIXTURE_MODE=mode,
                    FIXTURE_ROOT=str(root), DOTFILES_VALIDATION_ROOT=str(root), TMPDIR=str(root.parent), GIT_INDEX_FILE=str(index),
                    CI_CHECK_CACHE_DIR=str(root.parent / "cache"))
    if mode in ("metadata", "no-python-metadata"):
        data = root / "meta-data"
        write(root, data.name, "metadata fixture\n")
        data.chmod(0o641)
        os.utime(data, ns=(1_700_000_000_123_456_789,) * 2)
        (root / "relative").symlink_to(data.name)
        if hasattr(os, "setxattr"):
            try:
                os.setxattr(data, "user.validation-fixture", b"preserved")
            except OSError as error:
                if error.errno != errno.ENOTSUP:
                    raise
                print("Fixture filesystem does not support extended attributes.")
            else:
                env["FIXTURE_EXPECT_XATTR"] = "yes"
        elif platform.system() == "Darwin":
            import stat
            try:
                set_attr = subprocess.run(["/usr/bin/xattr", "-w", "org.dotfiles.validation-fixture",
                                           "Darwin CPython copystat omits this", str(data)],
                                          capture_output=True, text=True, timeout=10)
                if set_attr.returncode == 0:
                    env["FIXTURE_EXPECT_XATTR"] = "darwin-omit"
                else:
                    print("Darwin xattr fixture unavailable:", set_attr.stderr.strip())
            except FileNotFoundError:
                print("Darwin xattr fixture unavailable: /usr/bin/xattr not in sandbox.")
            try:
                os.chflags(data, stat.UF_NODUMP)
            except OSError as error:
                if error.errno not in (errno.ENOTSUP, errno.EPERM):
                    raise
            else:
                env["FIXTURE_EXPECT_FLAGS"] = "yes"
    if mode == "missing-bun":
        (tools / "bun").rename(tools / "hidden-bun")
    if mode == "no-python-metadata":
        (tools / "python3").rename(tools / "hidden-python3")
        env.pop("CI_CHECK_CACHE_DIR", None)
        assert shutil.which("python3", path=env["PATH"]) is None
    outputs = []
    for cmd in ([sys.executable, "-B", str(root / "scripts/validation.py")], [str(BINARY)]):
        write(root, "flake.nix", "worktree version\n")
        log.write_text("")
        result = subprocess.run(cmd + args, cwd=root, env=env, capture_output=True,
                                timeout=30, text=True)
        assert result.returncode == expected, (mode, result)
        transcript = re.sub(r", \d+\.\d{3}s", ", <elapsed>", result.stdout)
        calls = [json.loads(line) for line in log.read_text().splitlines()]
        assert not list(root.parent.glob("dotfiles-check*")), (mode, cmd)
        assert index.read_text() == "not a Git index\n"
        assert git(root, "show", "HEAD:flake.nix") == "index version"
        assert (root / "flake.nix").read_text() == (
            "editor wrote here\n" if mode == "source-mutation" else "worktree version\n"
        )
        outputs.append((transcript, result.stderr, calls))
    if mode == "no-python-metadata":
        (tools / "hidden-python3").rename(tools / "python3")
    python, blood = outputs
    if compare_logs:
        assert python == blood, (mode, python, blood)
    return python, blood


def execution_cases(parent):
    root = parent / "repo"
    execution_fixture(root)
    _, passed = execute_case(root, "success", [], 0)
    execute_case(root, "no-python-metadata", ["flake.nix"], 0)
    absolute = root / "absolute"
    absolute.symlink_to(root / "meta-data")
    _, rejected = execute_case(root, "absolute-symlink", ["flake.nix"], 1)
    assert rejected[1] == "Validation failed: External symlink cannot be validated safely: absolute\n"
    absolute.unlink()
    assert passed[0].endswith("PASS: selected validation completed; working tree untouched.\n")
    assert any(call[0] == "cache" and any(record.startswith("validation-tests=") for record in call[1]) for call in passed[2])
    _, failed = execute_case(root, "nix-failure", [], 1)
    assert "FAILED: Nix checks" in failed[1]
    assert any(call[0] == "bun" for call in failed[2])
    assert not any(call[0] == "cache" for call in failed[2])
    _, failed = execute_case(root, "snapshot-mutation", [], 1)
    assert "FAILED: source mutation" in failed[1]
    _, failed = execute_case(root, "dependency-failure", ["--packages-only", "--package=pi-demo"], 1)
    assert "FAILED: package dependencies" in failed[1]
    assert [call[1] for call in failed[2] if call[0] == "bun"] == [["install", "--frozen-lockfile"]]
    _, failed = execute_case(root, "flue-failure", [], 1)
    assert "FAILED: Flue adapter dependencies" in failed[1]
    assert sum(call[0] == "npm" for call in failed[2]) == 1
    python, blood = execute_case(root, "source-mutation", [], 1, compare_logs=False)
    assert python[1] == blood[1] and "results are stale" in blood[1]
    assert "PASS:" not in blood[0] and not any(call[0] == "cache" for call in blood[2])
    assert any(call[0] == "cache" for call in python[2])
    if platform.system() == "Darwin" and platform.machine() in ("arm64", "aarch64"):
        _, darwin = execute_case(root, "darwin-fixture", ["--platform", "darwin"], 0)
        assert "==> MacTraitor-Pro:" in darwin[0] and "==> Seqeratop:" in darwin[0]
        assert "==> format and lint:" not in darwin[0]
    elif platform.system() == "Linux" and platform.machine() == "x86_64":
        _, linux = execute_case(root, "nixos-fixture", ["--platform", "nixos"], 0)
        assert "==> full NixOS flake" in linux[0] and "==> format and lint:" not in linux[0]
        _, vm = execute_case(root, "vm-fixture", ["--platform", "hosts-vm"], 0)
        assert any(call[0] == "nix" and any(arg.endswith(".vm-nuc-lan-routing") for arg in call[1]) for call in vm[2])
        _, services = execute_case(root, "services-vm-fixture", ["--platform", "services-vm"], 0)
        assert any(call[0] == "nix" and any(arg.endswith(".vm-services-gatus-vm-test") for arg in call[1]) for call in services[2])
    _, missing = execute_case(root, "missing-bun", ["--packages-only", "--package=pi-demo"], 1)
    assert "missing bun; enter the repository dev shell" in missing[1]


def snapshot_edge_cases(parent):
    root = parent / "repo"
    execution_fixture(root)
    # First seed the tool fixture and compare ordinary dangling paths.
    execute_case(root, "success", [], 0)
    tools = parent / "tools"
    env = clean_env(PATH=str(tools), TMPDIR=str(parent), DOTFILES_VALIDATION_ROOT=str(root),
                    FIXTURE_ROOT=str(root), FIXTURE_LOG=str(tools / "calls.jsonl"))

    def validate(*args, mode="fixture"):
        return subprocess.run([str(BINARY), *args], cwd=parent, env=env | {"FIXTURE_MODE": mode},
                              capture_output=True, text=True, timeout=30)

    # Track the names first so a filesystem type not represented by Git's
    # index still makes it into a snapshot's dirty-source list.
    for name in ("fifo", "socket", "blocked/child"):
        write(root, name, "index version\n")
        git(root, "add", name)
    git(root, "commit", "-qm", "track paths later replaced by odd filesystem objects")
    for name in ("fifo", "socket", "blocked/child"):
        (root / name).unlink()
    (root / "blocked").rmdir()
    write(root, "blocked", "not a directory\n")
    os.mkfifo(root / "fifo")
    socket_path = root / "socket"
    (root / "loop-a").symlink_to("loop-b")
    (root / "loop-b").symlink_to("loop-a")
    # AF_UNIX has a small platform-specific limit. Use a relative path so the
    # fixture also fits inside the Nix builder's tmp directory.
    import socket
    cwd_fd = os.open(".", os.O_RDONLY)
    with socket.socket(socket.AF_UNIX) as sock:
        try:
            os.chdir(root)
            sock.bind(socket_path.name)
        finally:
            os.fchdir(cwd_fd)
            os.close(cwd_fd)
        unrelated = validate("flake.nix")
        assert unrelated.returncode == 0, unrelated
        for scope, diagnostic in (
            ("fifo", "Special file cannot be snapshotted: fifo"),
            ("socket", "Special file cannot be snapshotted: socket"),
            ("blocked/child", "Non-directory source parent cannot be snapshotted: blocked/child"),
            ("loop-a", "Symlink loop cannot be validated safely: loop-a"),
        ):
            rejected = validate(scope)
            assert rejected.returncode == 1 and diagnostic in rejected.stderr and "PASS:" not in rejected.stdout, rejected
    regular = root / "flake.nix"
    try:
        regular.chmod(0o7755)
    except PermissionError:
        # Nix blocks setuid and setgid. The sticky bit still exercises stripping.
        regular.chmod(0o1755)
    source_mode = regular.stat().st_mode & 0o7777
    assert source_mode & 0o7000, f"fixture filesystem cleared every special mode bit: {source_mode:o}"
    stripped = validate("flake.nix", mode="special-bits")
    assert stripped.returncode == 0, stripped
    assert stripped.stderr.count("Note: stripped special permission bits from snapshot files.") == 1, stripped
    assert regular.stat().st_mode & 0o7777 == source_mode


HYGIENE_TOOL = r'''import json, pathlib, sys
name = pathlib.Path(sys.argv[0]).name
args = sys.argv[1:]
assert len(args[args.index("--") + 1:]) == 1, args
file = args[-1]
if name == "ruff":
    data = [
        {"filename": str(pathlib.Path(file).resolve()), "location": {"row": line},
         "end_location": {"row": line}, "code": code, "message": message}
        for line, code, message in [(1, "F821", "old lint"), (4, "F821", "new lint"),
                                    (2, "invalid-syntax", "syntax outside scope")]
    ]
elif name == "shellcheck":
    data = [dict(file=file, line=2, endLine=2, code=code, level="warning", message=message)
            for code, message in [(2086, "actionable shell lint"), (2345, "filtered shell lint")]]
else:
    data = [{"file": file, "ruleId": "fixture-advisory", "message": "new ast lint",
             "range": {"start": {"line": 0}, "end": {"line": 0}}}]
print(json.dumps(data))
sys.exit(1)
'''


def hygiene_cases(parent):
    root = parent / "repo"
    root.mkdir()
    git(root, "init", "-q")
    git(root, "config", "user.name", "Validation differential fixture")
    git(root, "config", "user.email", "validation@example.invalid")
    write(root, "scripts/validation.py", ORACLE.read_text())
    write(root, "scripts/dirt.py", "old = 1\nsyntax = 1\nuntouched = 1\nchanged = 1\n")
    git(root, "add", ".")
    git(root, "commit", "-qm", "hygiene baseline")
    write(root, "scripts/dirt.py", "old = 1\nsyntax = 1\nuntouched = 1\nchanged = 2\n")
    write(root, "bin/test shell", "#!/bin/bash\necho something\n")
    write(root, "modules/new.nix", "{}\n")
    tools = parent / "tools"
    tools.mkdir()
    (tools / "git").symlink_to(Path(shutil.which("git")).resolve())
    (tools / "uname").symlink_to(Path(shutil.which("uname")).resolve())
    for name in ("ruff", "shellcheck", "ast-grep"):
        write(tools, name, "#!" + sys.executable + "\n" + HYGIENE_TOOL)
        (tools / name).chmod(0o755)
    env = clean_env(PATH=str(tools), TMPDIR=str(parent), DOTFILES_VALIDATION_ROOT=str(root))
    for missing in (False, True):
        if missing:
            (tools / "ruff").rename(tools / "hidden-ruff")
        reports = []
        for command in ([sys.executable, "-B", str(root / "scripts/validation.py")], [str(BINARY)]):
            result = subprocess.run(command + ["--hygiene", "scripts/dirt.py", "bin", "modules"], cwd=root, env=env,
                                    capture_output=True, timeout=30, text=True)
            assert result.returncode == 0 and not result.stderr, result
            assert not list(parent.glob("dotfiles-check*"))
            reports.append(re.sub(r", \d+\.\d{3}s", ", <elapsed>", result.stdout))
        assert reports[0] == reports[1], reports
        report = reports[1]
        assert "old lint" not in report and "filtered shell lint" not in report
        assert "actionable shell lint" in report and "new ast lint" in report
        if missing:
            assert "ruff: not installed; skipped" in report
        else:
            assert "new lint" in report and "syntax outside scope" in report


if __name__ == "__main__":
    FIXTURES = Path(os.environ.get("BLOOD_VALIDATION_FIXTURES", HERE / "build"))
    FIXTURES.mkdir(parents=True, exist_ok=True)
    compare(ROOT, ["--full"])
    compare(ROOT, ["--ci"], env=clean_env(VALIDATION_BASE="0"))
    compare(ROOT, ["scripts/validation-blood"])
    unsupported = "nixos" if platform.system() == "Darwin" else "darwin"
    compare(ROOT, ["--platform", unsupported], 2, plan=False)
    with tempfile.TemporaryDirectory(prefix="planner-", dir=FIXTURES) as path:
        root = Path(path) / "repo"
        root.mkdir()
        planner_cases(root)
    with tempfile.TemporaryDirectory(prefix="git-path-", dir=FIXTURES) as path:
        root = Path(path) / "repo"
        root.mkdir()
        git_path_encoding_cases(root)
    with tempfile.TemporaryDirectory(prefix="execution-", dir=FIXTURES) as path:
        execution_cases(Path(path))
    with tempfile.TemporaryDirectory(prefix="snapshot-edge-", dir=FIXTURES) as path:
        snapshot_edge_cases(Path(path))
    with tempfile.TemporaryDirectory(prefix="hygiene-", dir=FIXTURES) as path:
        hygiene_cases(Path(path))
    print("Validation planner, execution, and hygiene match Python on bounded fixtures (stale cache guard checked separately).")
