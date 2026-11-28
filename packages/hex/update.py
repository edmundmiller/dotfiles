"""Refresh Hex's release resources and Cargo Git pins after Renovate edits version."""

import json
import re
import subprocess
import tomllib
from pathlib import Path
from urllib.parse import urlsplit


def run_json(*args):
    return json.loads(subprocess.check_output(args, text=True))


def main():
    package = Path(__file__).resolve().parent
    definition = package / "default.nix"
    text = definition.read_text()
    version = re.search(r'  version = "([^"]+)";', text)[1]
    tag = f"v{version}"
    source = run_json(
        "nix", "store", "prefetch-file", "--json", "--unpack",
        f"https://github.com/anomalyco/hex/archive/refs/tags/{tag}.tar.gz",
    )
    upstream = Path(source["storePath"])
    manifest = tomllib.loads((upstream / "Cargo.toml").read_text())
    if manifest["package"]["version"] != version:
        raise ValueError(f"{tag} does not contain Hex {version}")
    lock = tomllib.loads((upstream / "Cargo.lock").read_text())
    output_hashes = {}
    # importCargoLock needs one hash per Git revision, even for workspace crates.
    revisions = set()
    for dependency in lock["package"]:
        source_url = dependency.get("source", "")
        if not source_url.startswith("git+"):
            continue
        parsed = urlsplit(source_url.removeprefix("git+"))
        revision = parsed.fragment
        if revision in revisions:
            continue
        url = parsed._replace(query="", fragment="").geturl()
        fetched = run_json(
            "nix-prefetch-git", "--url", url, "--rev", revision,
            "--fetch-submodules",
        )
        hash_value = subprocess.check_output(
            ["nix", "hash", "convert", "--hash-algo", "sha256", "--to", "sri", fetched["sha256"]],
            text=True,
        ).strip()
        revisions.add(revision)
        output_hashes[f'{dependency["name"]}-{dependency["version"]}'] = hash_value
    release = run_json(
        "nix", "store", "prefetch-file", "--json",
        f"https://github.com/anomalyco/hex/releases/download/{tag}/hex-{version}-macos-arm64.zip",
    )
    # Compute everything before editing so a failed fetch cannot leave mixed pins.
    text, source_count = re.subn(
        r'(  src = fetchFromGitHub \{.*?    hash = ")[^"]+(";)',
        lambda match: match[1] + source["hash"] + match[2], text, flags=re.S,
    )
    hashes = "\n".join(f'      "{name}" = "{value}";' for name, value in output_hashes.items())
    text, cargo_count = re.subn(
        r'    outputHashes = \{\n.*?    \};',
        lambda _: f"    outputHashes = {{\n{hashes}\n    }};", text, flags=re.S,
    )
    text, release_count = re.subn(
        r'(  releaseBundle = fetchurl \{.*?    hash = ")[^"]+(";)',
        lambda match: match[1] + release["hash"] + match[2], text, flags=re.S,
    )
    if (source_count, cargo_count, release_count) != (1, 1, 1):
        raise ValueError("Expected exactly one Hex source, Cargo hash set and release bundle")
    harness_path = package / "package-harness.json"
    harness = harness_path.read_text()
    old_ref = json.loads(harness)["ref"]
    harness = harness.replace(json.dumps(old_ref), json.dumps(tag), 1)
    definition.write_text(text)
    harness_path.write_text(harness)
    print(f"Refreshed Hex {tag}: source, release ZIP, {len(output_hashes)} Cargo Git pins and patch harness")


if __name__ == "__main__":
    main()
