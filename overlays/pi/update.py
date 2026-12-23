#!/usr/bin/env -S uv run --script
# /// script
# dependencies = []
# ///
"""Pin an exact upstream Pi flake release without changing other agent inputs."""

import argparse
import json
from pathlib import Path
import re
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Writable overlays/pi directory")
    parser.add_argument("version", help="Exact Pi release version")
    args = parser.parse_args()
    if not re.fullmatch(r"\d+\.\d+\.\d+", args.version):
        parser.error("version must be an exact stable release, for example 1.5.0")

    directory = args.directory.resolve()
    harness_path = directory / "package-harness.json"
    harness = json.loads(harness_path.read_text())
    current = harness["ref"].removeprefix("v")
    if args.version == current:
        print(f"Pi {args.version} is already pinned; continuing to rebuild.")
        return
    if tuple(map(int, args.version.split("."))) < tuple(map(int, current.split("."))):
        parser.error(f"refusing to downgrade Pi from {current} to {args.version}")

    root = directory.parent.parent
    flake_path = root / "flake.nix"
    lock_path = root / "flake.lock"
    flake, count = re.subn(
        r'pi\.url = "github:earendil-works/pi/(?:stable|v\d+\.\d+\.\d+)";',
        f'pi.url = "github:earendil-works/pi/v{args.version}";',
        flake_path.read_text(),
    )
    if count != 1:
        parser.error("Pi update: expected exactly one upstream Pi input in flake.nix")

    originals = {path: path.read_bytes() for path in (flake_path, lock_path, harness_path)}
    try:
        flake_path.write_text(flake)
        subprocess.run(["nix", "flake", "lock", str(root)], check=True)
        harness["ref"] = f"v{args.version}"
        harness_path.write_text(json.dumps(harness, indent=2) + "\n")
    except BaseException:
        for path, content in originals.items():
            path.write_bytes(content)
        raise
    print(f"Pinned Pi {args.version}. Rebuild through hey re to activate it.")


if __name__ == "__main__":
    main()
