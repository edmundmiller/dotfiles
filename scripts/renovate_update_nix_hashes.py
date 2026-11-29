#!/usr/bin/env python3
"""Refresh Nix source, release, npm and Bun hashes after Renovate edits manifests or pins."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


DIFF_PATHSPECS = (
    "packages/**/*.nix",
    "packages/*.nix",
    "packages/**/package-lock.json",
    "packages/**/bun.lock",
    "flake.nix",
)

URL_SRC_EXPR = """
let
  lock = builtins.fromJSON (builtins.readFile (ROOT_JSON + "/flake.lock"));
  locked = lock.nodes.${lock.nodes.${lock.root}.inputs.nixpkgs}.locked;
  nixpkgsSrc =
    if locked.type == "github" then
      builtins.fetchTree {
        type = "github";
        inherit (locked) owner repo rev narHash;
      }
    else
      builtins.fetchTree {
        type = "tarball";
        inherit (locked) url narHash;
      };
  pkgPath = ROOT_JSON + "/" + REL_PATH_JSON;
  candidateSystems = [ "x86_64-linux" "aarch64-darwin" "aarch64-linux" ];
  mkPkgs = sys: import nixpkgsSrc.outPath {
    system = sys;
    config.allowUnfree = true;
    overlays = [ ];
  };
  probeDrv = (mkPkgs PROBE_SYS_JSON).callPackage pkgPath { };
  declaredPlatforms = probeDrv.meta.platforms or candidateSystems;
  selectedSystems = builtins.filter (sys: builtins.elem sys declaredPlatforms) candidateSystems;
  evalFor = sys:
    let
      drv = (mkPkgs sys).callPackage pkgPath { };
      src = drv.src or (throw ("Missing src attribute in " + REL_PATH_JSON));
      urls = if src ? urls then src.urls else if src ? url then [ src.url ] else [ ];
    in
    if urls == [ ] || !(src ? outputHash) then
      throw ("Expected URL fixed-output src in " + REL_PATH_JSON)
    else
      {
        system = sys;
        url = builtins.head urls;
        oldHash = src.outputHash;
        algo = if (src.outputHashAlgo or null) != null && src.outputHashAlgo != "" then src.outputHashAlgo else "sha256";
        mode = src.outputHashMode or "flat";
      };
in
map evalFor selectedSystems
"""


def run(args, *, cwd=None, env=None, capture=False):
    result = subprocess.run(
        args,
        cwd=cwd,
        env=env,
        text=True,
        stdout=subprocess.PIPE if capture else None,
        check=True,
    )
    return result.stdout if capture else ""


def resolve_repo_root(root=None):
    if root is not None:
        return Path(root).resolve()
    probe = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    if probe.returncode == 0 and probe.stdout.strip():
        return Path(probe.stdout.strip()).resolve()
    return Path.cwd().resolve()


def changed_files(root):
    output = subprocess.run(
        ["git", "diff", "--name-only", "--", *DIFF_PATHSPECS],
        cwd=root,
        text=True,
        stdout=subprocess.PIPE,
        check=False,
    ).stdout
    return [
        line
        for line in output.splitlines()
        if line and not line.endswith("/bun.nix")
    ]


def attr_for_file(rel_path):
    rel = rel_path.removeprefix("packages/")
    if rel.endswith("/default.nix"):
        return Path(rel).parent.name
    return Path(rel).stem


def flake_package_system(root, attr):
    for system in ("x86_64-linux", "aarch64-darwin"):
        apply_expr = (
            "p: let platforms = p.meta.platforms or null; "
            f'in if platforms == null || builtins.elem "{system}" platforms '
            'then p.name else throw "unsupported platform"'
        )
        probe = subprocess.run(
            [
                "nix",
                "--accept-flake-config",
                "eval",
                "--raw",
                "--no-write-lock-file",
                f".#packages.{system}.{attr}",
                "--apply",
                apply_expr,
            ],
            cwd=root,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        if probe.returncode == 0:
            return system
    return None


def has_dependency_fod(text):
    return bool(
        re.search(
            r"\b(?:cargoHash|vendorHash|npmDepsHash|fetchBunDeps|importCargoLock|fetchCargoVendor|fetchPnpmDeps)\b",
            text,
        )
    )


def is_pure_url_package(text):
    has_url_fetcher = bool(re.search(r"\b(?:fetchurl|fetchzip)\b", text))
    has_git_fetcher = bool(re.search(r"\b(?:fetchFromGitHub|fetchFromGitLab)\b", text))
    return has_url_fetcher and not has_git_fetcher and not has_dependency_fod(text)


def prefetch_url_hash(url, algo, mode, strip_root):
    if mode == "recursive" and not strip_root:
        fetched = json.loads(
            run(
                ["nix", "store", "prefetch-file", "--json", "--hash-type", algo, url],
                capture=True,
            )
        )
        with tempfile.TemporaryDirectory(prefix="renovate-unpack-") as unpack_dir:
            if url.lower().endswith(".zip"):
                run(["unzip", "-q", fetched["storePath"], "-d", unpack_dir])
            else:
                run(["tar", "-xf", fetched["storePath"], "-C", unpack_dir])
            return run(
                ["nix", "hash", "path", "--algo", algo, unpack_dir],
                capture=True,
            ).strip()

    command = ["nix", "store", "prefetch-file", "--json", "--hash-type", algo]
    if mode == "recursive":
        command.append("--unpack")
    command.append(url)
    return json.loads(run(command, capture=True))["hash"]


def replace_hash_literals(text, replacements, rel_path):
    literal_map = {}
    for old_hash, new_hash in replacements.items():
        old_literal = f'"{old_hash}"'
        if old_literal not in text:
            raise ValueError(
                f"Could not find hash literal {old_literal} in {rel_path}"
            )
        literal_map[old_literal] = f'"{new_hash}"'
    if not literal_map:
        return text
    pattern = re.compile("|".join(re.escape(lit) for lit in literal_map))
    return pattern.sub(lambda match: literal_map[match.group(0)], text)


def eval_url_package_specs(root, rel_path, probe_system="x86_64-linux"):
    expr = (
        URL_SRC_EXPR.replace("ROOT_JSON", json.dumps(str(root)))
        .replace("REL_PATH_JSON", json.dumps(rel_path))
        .replace("PROBE_SYS_JSON", json.dumps(probe_system))
    )
    eval_raw = run(
        [
            "nix",
            "--accept-flake-config",
            "eval",
            "--impure",
            "--json",
            "--no-write-lock-file",
            "--expr",
            expr,
        ],
        cwd=root,
        capture=True,
    )
    return json.loads(eval_raw)


def refresh_pure_url_package(root, rel_path, attr, system):
    package_file = root / rel_path
    original_text = package_file.read_text()
    strip_root = not bool(re.search(r"\bstripRoot\s*=\s*false\s*;", original_text))
    specs = eval_url_package_specs(root, rel_path, system)
    if not specs:
        raise RuntimeError(f"No supported URL sources evaluated for {rel_path}")

    # Prefetch all unique artifacts before mutating the file so failures stay atomic.
    replacements = {}
    seen_queries = {}
    for item in specs:
        old_hash = item["oldHash"]
        algo = (
            old_hash.split("-", 1)[0]
            if "-" in old_hash
            else item["algo"]
        )
        key = (item["url"], algo, item["mode"], strip_root)
        if key not in seen_queries:
            seen_queries[key] = prefetch_url_hash(*key)
        new_hash = seen_queries[key]
        if old_hash in replacements and replacements[old_hash] != new_hash:
            raise ValueError(
                f"Conflicting hashes for shared placeholder {old_hash} in {rel_path}"
            )
        replacements[old_hash] = new_hash

    updated_text = replace_hash_literals(original_text, replacements, rel_path)
    if updated_text != original_text:
        package_file.write_text(updated_text)
    print(f"Refreshed {len(replacements)} URL hash(es) for {attr} ({rel_path})")


def refresh_darwin_github_source(root, rel_path, attr):
    package_file = root / rel_path
    original_text = package_file.read_text()
    if has_dependency_fod(original_text):
        raise RuntimeError(
            f"{rel_path} is Darwin-only with dependency FODs; provide {package_file.parent / 'update.py'} for Linux refresh"
        )
    meta_raw = run(
        [
            "nix",
            "--accept-flake-config",
            "eval",
            "--json",
            "--no-write-lock-file",
            f".#packages.aarch64-darwin.{attr}",
            "--apply",
            "p: let s = p.src or p.passthru.trajectory.src; in { inherit (s) owner repo; rev = s.rev or s.tag; oldHash = s.outputHash; }",
        ],
        cwd=root,
        capture=True,
    )
    meta = json.loads(meta_raw)
    archive_url = f"https://github.com/{meta['owner']}/{meta['repo']}/archive/{meta['rev']}.tar.gz"
    fetched = json.loads(
        run(
            ["nix", "store", "prefetch-file", "--json", "--unpack", archive_url],
            cwd=root,
            capture=True,
        )
    )
    updated_text = replace_hash_literals(
        original_text, {meta["oldHash"]: fetched["hash"]}, rel_path
    )
    if updated_text != original_text:
        package_file.write_text(updated_text)
    print(f"Refreshed Darwin GitHub source hash for {attr} ({rel_path})")


def align_package_harness(root, rel_path, attr, system):
    if not rel_path.endswith("/default.nix"):
        return
    harness_path = (root / rel_path).parent / "package-harness.json"
    if not harness_path.is_file():
        return
    harness_raw = harness_path.read_text()
    harness_data = json.loads(harness_raw)
    old_ref = harness_data.get("ref")
    if not isinstance(old_ref, str) or re.fullmatch(r"[0-9a-f]{40}", old_ref):
        return

    probe = subprocess.run(
        [
            "nix",
            "--accept-flake-config",
            "eval",
            "--raw",
            "--no-write-lock-file",
            f".#packages.{system}.{attr}",
            "--apply",
            'p: p.src.rev or p.src.tag or p.passthru.trajectory.src.rev or ""',
        ],
        cwd=root,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    new_ref = probe.stdout.strip()
    if probe.returncode == 0 and new_ref and new_ref != old_ref:
        updated, count = re.subn(
            r'("ref"\s*:\s*")[^"]+(")',
            lambda match: match[1] + new_ref + match[2],
            harness_raw,
            count=1,
        )
        if count != 1:
            raise ValueError(f"Expected one ref field in {harness_path.relative_to(root)}")
        harness_path.write_text(updated)
        print(f"Aligned {harness_path.relative_to(root)} ref to {new_ref}")


def find_package_definition(root, start_dir):
    packages_root = (root / "packages").resolve()
    current = start_dir.resolve()
    while current == packages_root or packages_root in current.parents:
        candidate = current / "default.nix"
        if candidate.is_file():
            return candidate
        if current == packages_root:
            break
        current = current.parent
    return None


def refresh_npm_deps_hash(root, lock_file):
    if not lock_file.is_file():
        return
    definition = find_package_definition(root, lock_file.parent)
    if definition is None:
        return
    text = definition.read_text()
    if not re.search(r'\bnpmDepsHash\s*=\s*"[^"]+"\s*;', text):
        return
    env = os.environ.copy()
    if re.search(r"\bnpmDepsFetcherVersion\s*=\s*2\s*;", text):
        env["NPM_FETCHER_VERSION"] = "2"
    new_hash = run(["prefetch-npm-deps", str(lock_file)], cwd=root, env=env, capture=True).strip()
    updated, count = re.subn(
        r'(\bnpmDepsHash\s*=\s*")[^"]+(";)',
        lambda match: match[1] + new_hash + match[2],
        text,
    )
    if count != 1:
        raise ValueError(f"Expected one npmDepsHash in {definition.relative_to(root)}")
    if updated != text:
        definition.write_text(updated)
    print(f"Refreshed npmDepsHash in {definition.relative_to(root)} from {lock_file.relative_to(root)}")


def refresh_bun_nix(root, package_dir):
    bun_lock = package_dir / "bun.lock"
    bun_nix = package_dir / "bun.nix"
    if not bun_lock.is_file() or not bun_nix.is_file():
        return
    with tempfile.TemporaryDirectory(prefix="renovate-bun2nix-") as temp_dir:
        generated = Path(temp_dir) / "bun.nix"
        run(["bun2nix", "-l", str(bun_lock), "-o", str(generated)], cwd=root)
        run(["deadnix", "--edit", str(generated)], cwd=root)
        run(["nixfmt", str(generated)], cwd=root)
        bun_nix.write_text(generated.read_text())
    print(f"Regenerated {bun_nix.relative_to(root)} from {bun_lock.relative_to(root)}")


def refresh_nix_package(root, rel_path):
    package_file = root / rel_path
    if not package_file.is_file():
        return
    if rel_path.endswith("/default.nix"):
        custom_updater = package_file.parent / "update.py"
        if custom_updater.is_file():
            print(f"Running package updater {custom_updater.relative_to(root)}")
            run([sys.executable, str(custom_updater)], cwd=root)
            return

    attr = attr_for_file(rel_path)
    system = flake_package_system(root, attr)
    if system is None:
        raise RuntimeError(
            f"Changed Nix package {rel_path} (.#{attr}) is not exposed on x86_64-linux or aarch64-darwin"
        )

    text = package_file.read_text()
    if is_pure_url_package(text):
        refresh_pure_url_package(root, rel_path, attr, system)
        return

    if system == "aarch64-darwin":
        refresh_darwin_github_source(root, rel_path, attr)
        align_package_harness(root, rel_path, attr, system)
        return

    print(f"Refreshing Nix hashes for .#{attr} ({rel_path}) with nix-update")
    run(["nix-update", "--flake", "--version=skip", attr], cwd=root)
    align_package_harness(root, rel_path, attr, system)


def main(root=None):
    repo_root = resolve_repo_root(root)
    files = changed_files(repo_root)
    if not files:
        print("No changed Nix package files, JS locks or Hunk input; skipping refresh.")
        return 0

    nix_files = []
    npm_locks = set()
    bun_lock_dirs = set()
    update_hunk = False

    for rel_path in files:
        if rel_path == "flake.nix":
            update_hunk = True
        elif rel_path.endswith(".nix"):
            nix_files.append(rel_path)
            if rel_path.endswith("/default.nix"):
                pkg_dir = repo_root / Path(rel_path).parent
                if (pkg_dir / "package-lock.json").is_file():
                    npm_locks.add(pkg_dir / "package-lock.json")
                if (pkg_dir / "bun.lock").is_file() and (pkg_dir / "bun.nix").is_file():
                    bun_lock_dirs.add(pkg_dir)
        elif rel_path.endswith("/package-lock.json"):
            npm_locks.add(repo_root / rel_path)
        elif rel_path.endswith("/bun.lock"):
            bun_lock_dirs.add((repo_root / rel_path).parent)

    if update_hunk and (repo_root / "flake.nix").is_file():
        print("Refreshing flake lock for Hunk (flake.nix)")
        run(["nix", "--accept-flake-config", "flake", "update", "hunk"], cwd=repo_root)

    for rel_path in nix_files:
        refresh_nix_package(repo_root, rel_path)

    for lock_file in sorted(npm_locks):
        refresh_npm_deps_hash(repo_root, lock_file)

    for pkg_dir in sorted(bun_lock_dirs):
        refresh_bun_nix(repo_root, pkg_dir)

    return 0


if __name__ == "__main__":
    sys.exit(main())
