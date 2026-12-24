"""Exercise the local default, Python rollback, and fail-closed Nix launchers."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from compare import BINARY, ROOT, clean_env, git, write


def launchers(parent):
    root = parent / "checkout with spaces"
    root.mkdir()
    foreign = parent / "foreign"
    foreign.mkdir()
    git(root, "init", "-q")
    git(foreign, "init", "-q")
    git(root, "config", "user.name", "Validation launcher fixture")
    git(root, "config", "user.email", "validation@example.invalid")
    files = ["bin/hey.d/check", "bin/hey.d/.lib/machine-lock", "bin/qa-changed",
             "scripts/validation.py", "scripts/validation-blood/default.nix", "scripts/validation-blood/launch"]
    for rel in files:
        write(root, rel, (ROOT / rel).read_text())
    git(root, "add", ".")
    git(root, "commit", "-qm", "launcher baseline")
    # A failing/stale shipped copy must not be used instead of the selected root.
    write(root, "scripts/validation-blood/default.nix", "dirty Nix recipe marker\n")
    write(root, "owned space.md", "dirty scope belongs to this checkout\n")
    write(foreign, "foreign.md", "different checkout\n")
    out = parent / "out"
    (out / "bin").mkdir(parents=True)
    (out / "bin/validation-blood").symlink_to(BINARY)
    tools = parent / "tools"
    tools.mkdir()
    log = parent / "nix.jsonl"
    shim = tools / "nix"
    write(tools, "nix", f"#!{sys.executable}\n" + r'''
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
assert args[0] == 'build' and '--no-link' in args and '--no-write-lock-file' in args
assert args[-1] == 'package'
recipe = Path(args[args.index('--file') + 1])
assert recipe.read_text() == 'dirty Nix recipe marker\n'
assert 'NIX_GITHUB_TOKEN' not in os.environ
assert 'GIT_INDEX_FILE' not in os.environ
with open(os.environ['FIXTURE_NIX_LOG'], 'a') as out:
    out.write(json.dumps(str(recipe)) + '\n')
if os.environ.get('FIXTURE_NIX_FAILURE'):
    print('fixture nix: compilation failed', file=sys.stderr)
    sys.exit(23)
print(os.environ['FIXTURE_NIX_OUTPUT'])
''')
    shim.chmod(0o755)
    env = clean_env(PATH=str(tools) + os.pathsep + os.environ["PATH"],
                    MISE_PROJECT_ROOT=str(root), FLAKE_DIR=str(foreign), DOTFILES_VALIDATION_ROOT=str(foreign),
                    FIXTURE_NIX_OUTPUT=str(out), FIXTURE_NIX_LOG=str(log), TMPDIR=str(parent),
                    HEY_CHECK_LOG=str(parent / "check.log"), HEY_MACHINE_LOCK=str(parent / "machine.lock"))
    env.pop("HEY_VALIDATION_RUNNER", None)

    def invoke(path, *args, **settings):
        return subprocess.run(["bash", str(root / path), *args], cwd=foreign,
                              env=env | settings, text=True, capture_output=True, timeout=30)

    for path in ("bin/hey.d/check", "bin/qa-changed"):
        blood = invoke(path, "--plan", "owned space.md", GIT_INDEX_FILE=str(parent / "bogus-index"),
                       NIX_GITHUB_TOKEN="fixture-token-not-a-credential")
        assert blood.returncode == 0 and not blood.stderr, blood
        plan = json.loads(blood.stdout)
        assert plan["files"] == ["owned space.md"] and plan["hooks"] == (path == "bin/hey.d/check"), plan
        assert log.is_file(), "default launcher did not build the Blood package"
        before = log.read_text()
        python = invoke(path, "--plan", "owned space.md", HEY_VALIDATION_RUNNER="python", FIXTURE_NIX_FAILURE="1")
        assert (python.returncode, json.loads(python.stdout), python.stderr) == (0, plan, ""), python
        assert log.read_text() == before
        failure = invoke(path, "--plan", "owned space.md", FIXTURE_NIX_FAILURE="1")
        assert failure.returncode == 23 and not failure.stdout, failure
        assert "fixture nix: compilation failed" in failure.stderr and "HEY_VALIDATION_RUNNER=python" in failure.stderr
        assert "fixture-token-not-a-credential" not in blood.stdout + blood.stderr
        before = log.read_text()
        unknown = invoke(path, "--plan", HEY_VALIDATION_RUNNER="typo")
        assert unknown.returncode == 2 and "Unknown HEY_VALIDATION_RUNNER" in unknown.stderr, unknown
        assert log.read_text() == before
    no_work = invoke("bin/hey.d/check", "a scope with no change")
    assert no_work.returncode == 0 and "PASS: no changed work in scope." in no_work.stdout, no_work
    assert "hey check: exit 0; full log:" in (parent / "check.log").read_text()
    recipes = [json.loads(line) for line in log.read_text().splitlines()]
    assert recipes == [str(root / "scripts/validation-blood/default.nix")] * 5, recipes


if __name__ == "__main__":
    sandbox = Path(os.environ.get("BLOOD_VALIDATION_FIXTURES", ROOT / "scripts/validation-blood/build"))
    sandbox.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="launcher-", dir=sandbox) as temp:
        launchers(Path(temp))
    print("Local validation defaults, dirty checkout binding, and explicit rollback pass.")
