#!/usr/bin/env -S uv run --script
# /// script
# dependencies = []
# [tool.uv]
# exclude-newer = "2026-11-28T00:00:00Z"
# ///
"""Run duplicate detection on current working bytes of Git-tracked regular files."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def main() -> int:
    if not shutil.which("npx"):
        print("Warning: npx not found, skipping jscpd check", file=sys.stderr)
        return 0

    root = Path(subprocess.check_output(
        ["git", "rev-parse", "--show-toplevel"], text=True
    ).strip())
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
    config = json.loads((root / ".jscpd.json").read_text())
    # Git already selected the inputs. A force-added tracked file must not be
    # hidden by .gitignore, and local excludes must not affect tracked coverage.
    config["gitignore"] = False
    config["output"] = str(root / config.get("output", ".jscpd-report"))

    env = os.environ.copy()
    # The pinned version needs no rolling release cutoff. npm refuses to combine
    # the shell's `before` with the user config's `min-release-age`.
    env.pop("NPM_CONFIG_BEFORE", None)
    env.pop("npm_config_before", None)

    with tempfile.TemporaryDirectory(prefix="jscpd-tracked-") as directory:
        snapshot = Path(directory)
        for name in tracked.split(b"\0"):
            if not name:
                continue
            relative = Path(os.fsdecode(name))
            source = root / relative
            # Match noSymlinks and omit deleted files and submodule directories.
            if not source.is_file() or any(
                (root / part).is_symlink() for part in (relative, *relative.parents)
            ):
                continue
            target = snapshot / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        (snapshot / ".jscpd.json").write_text(json.dumps(config))

        print("Running duplicate code detection on Git-tracked files...", flush=True)
        result = subprocess.run(
            ["npx", "-y", "jscpd@4.0.5", ".", "--config", ".jscpd.json"],
            cwd=snapshot,
            env=env,
        )

    if result.returncode == 0:
        print("✓ No significant code duplication detected")
    else:
        print("✗ Duplicate code detection failed", file=sys.stderr)
        print("Run 'python3 scripts/check_jscpd.py' to see details", file=sys.stderr)
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
