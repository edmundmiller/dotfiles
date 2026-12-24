"""Replay both current planners against committed first-parent deltas, without checkouts."""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from compare import ROOT, ORACLE, clean_env


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, env=clean_env(), text=True, timeout=30).strip()


def plan(command, args, base):
    result = subprocess.run(command + args, cwd=ROOT, capture_output=True, text=True, timeout=30,
                            env=clean_env(DOTFILES_VALIDATION_ROOT=str(ROOT), VALIDATION_BASE=base))
    return result.returncode, json.loads(result.stdout) if result.returncode == 0 else result.stdout, result.stderr


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--ref", default="origin/main")
    parser.add_argument("--count", type=int, default=100)
    opts = parser.parse_args()
    if git("status", "--porcelain"):
        parser.error("replay needs a clean checkout: both planners always include dirty files")
    tip = git("rev-parse", opts.ref)
    head = git("rev-parse", "HEAD")
    commits = git("rev-list", "--first-parent", "--parents", f"--max-count={opts.count}", tip).splitlines()
    if len(commits) != opts.count:
        parser.error(f"only {len(commits)} commits available for replay")
    oracle = [sys.executable, "-B", str(ORACLE)]
    candidate = [str(opts.binary.resolve())]
    count = 0
    mismatches = []
    for row in commits:
        rev, base, *_ = row.split()
        for mode in ((), ("--ci", "--platform", "darwin"), ("--ci", "--platform", "hosts-vm"),
                     ("--ci", "--platform", "services-vm")):
            args = ["--plan", "--base-ref", base, "--head-ref", rev, *mode]
            expected, observed = plan(oracle, args, base), plan(candidate, args, base)
            count += 1
            if expected != observed or expected[0] != 0:
                mismatches.append({"revision": rev, "mode": mode, "python": expected, "blood": observed})
    if head != git("rev-parse", "HEAD") or git("status", "--porcelain"):
        parser.error("checkout changed during replay; discard the results")
    print(json.dumps({"tip": tip, "commits": len(commits), "comparisons": count,
                      "workspace_manifests_at": head, "mismatches": mismatches}, indent=2))
    return bool(mismatches)


if __name__ == "__main__":
    sys.exit(main())
