"""gpl pulls upstream work into jj and plain Git checkouts without losing local work."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ALIASES = ROOT / "config/git/aliases.zsh"


@pytest.fixture
def env(tmp_path):
    for tool in ("zsh", "git", "jj"):
        assert shutil.which(tool), f"{tool} is required to check gpl"
    gitconfig = tmp_path / "gitconfig"
    gitconfig.write_text(
        "[user]\n\tname = Test\n\temail = test@example.invalid\n"
        "[init]\n\tdefaultBranch = main\n"
    )
    jjconfig = tmp_path / "jjconfig.toml"
    jjconfig.write_text('user.name = "Test"\nuser.email = "test@example.invalid"\n')
    return {
        "PATH": os.environ["PATH"],
        "HOME": str(tmp_path),
        "GIT_CONFIG_GLOBAL": str(gitconfig),
        "GIT_CONFIG_NOSYSTEM": "1",
        "JJ_CONFIG": str(jjconfig),
    }


def run(env, cwd, *argv, check=True):
    result = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True)
    if check:
        assert result.returncode == 0, result.stdout + result.stderr
    return result


def gpl(env, cwd, check=True):
    return run(env, cwd, "zsh", "-f", "-c", 'source "$1"; gpl', "gpl-test", str(ALIASES), check=check)


def commit(env, repo, name):
    (repo / name).write_text(name)
    run(env, repo, "git", "add", name)
    run(env, repo, "git", "commit", "-m", name)


@pytest.fixture
def upstream(env, tmp_path):
    """A remote with one commit, and a seed clone that can publish more."""
    remote = tmp_path / "remote.git"
    run(env, tmp_path, "git", "init", "--bare", str(remote))
    seed = tmp_path / "seed"
    run(env, tmp_path, "git", "clone", str(remote), str(seed))
    commit(env, seed, "base")
    run(env, seed, "git", "push", "origin", "main")
    return remote, seed


def publish(env, seed, name):
    commit(env, seed, name)
    run(env, seed, "git", "push", "origin", "main")


def test_gpl_rebases_jj_work_onto_fetched_trunk(env, tmp_path, upstream):
    remote, seed = upstream
    work = tmp_path / "work"
    run(env, tmp_path, "jj", "git", "clone", "--colocate", str(remote), str(work))
    run(env, work, "jj", "new", "main@origin", "-m", "local commit")
    (work / "committed").write_text("committed")
    run(env, work, "jj", "new")
    (work / "uncommitted").write_text("uncommitted")
    publish(env, seed, "upstream")
    nested = work / "nested" / "deeper"
    nested.mkdir(parents=True)

    gpl(env, nested)

    assert (work / "upstream").read_text() == "upstream"
    assert (work / "committed").read_text() == "committed"
    assert (work / "uncommitted").read_text() == "uncommitted"
    ahead = run(env, work, "jj", "log", "--no-graph", "-r", "main@origin..@", "-T", 'description.first_line() ++ "\n"')
    assert ahead.stdout.splitlines() == ["", "local commit"]


def test_gpl_leaves_jj_work_alone_when_fetch_fails(env, tmp_path, upstream):
    remote, seed = upstream
    work = tmp_path / "work"
    run(env, tmp_path, "jj", "git", "clone", "--colocate", str(remote), str(work))
    (work / "uncommitted").write_text("uncommitted")
    before = run(env, work, "jj", "log", "--no-graph", "-r", "@-", "-T", "commit_id").stdout
    shutil.rmtree(remote)

    result = gpl(env, work, check=False)

    assert result.returncode != 0
    assert (work / "uncommitted").read_text() == "uncommitted"
    assert run(env, work, "jj", "log", "--no-graph", "-r", "@-", "-T", "commit_id").stdout == before


def test_gpl_rebases_and_autostashes_in_plain_git(env, tmp_path, upstream):
    remote, seed = upstream
    work = tmp_path / "work"
    run(env, tmp_path, "git", "clone", str(remote), str(work))
    commit(env, work, "committed")
    (work / "base").write_text("dirty")
    publish(env, seed, "upstream")

    gpl(env, work)

    assert (work / "upstream").read_text() == "upstream"
    assert (work / "base").read_text() == "dirty"
    subjects = run(env, work, "git", "log", "--format=%s").stdout.splitlines()
    assert subjects == ["committed", "upstream", "base"]
