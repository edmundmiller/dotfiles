#!/usr/bin/env python3
"""Read-only package maintainer harness."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

METADATA = "package-harness.json"
REQUIRED_KEYS = {"source", "ref", "patches", "checks"}
# Optional: upstream subdirectory the patches are relative to (Nix sourceRoot).
OPTIONAL_KEYS = {"directory"}


class HarnessError(Exception):
    pass


@dataclass(frozen=True)
class Unit:
    group: str
    name: str
    path: Path

    @property
    def metadata_path(self) -> Path:
        return self.path / METADATA if self.path.is_dir() else self.path.with_suffix(f"{self.path.suffix}.{METADATA}")


def repo_root(start: Path | None = None) -> Path:
    current = (start or Path.cwd()).resolve()
    for candidate in (current, *current.parents):
        if (candidate / "flake.nix").is_file() and (candidate / "packages").is_dir() and (candidate / "overlays").is_dir():
            return candidate
    raise HarnessError("repository root not found (expected flake.nix, packages/, and overlays/)")


def discover(root: Path) -> list[Unit]:
    units: list[Unit] = []
    for group in ("overlays", "packages"):
        base = root / group
        for path in sorted(base.iterdir(), key=lambda item: item.name):
            if path.name.startswith(".") or path.name == "AGENTS.md":
                continue
            if path.is_dir():
                units.append(Unit(group, path.name, path))
            elif path.suffix == ".nix":
                units.append(Unit(group, path.stem, path))
    return units


def resolve_unit(root: Path, name: str) -> Unit:
    matches = [unit for unit in discover(root) if unit.name == name]
    if not matches:
        raise HarnessError(f"unit {name!r} not found")
    if len(matches) > 1:
        locations = ", ".join(f"{unit.group}/{unit.path.name}" for unit in matches)
        raise HarnessError(f"unit {name!r} is ambiguous: {locations}")
    unit = matches[0]
    if not unit.metadata_path.is_file():
        raise HarnessError(f"unit {name!r} is undeclared (missing {METADATA})")
    return unit


def load_metadata(unit: Unit) -> dict[str, object]:
    try:
        data = json.loads(unit.metadata_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise HarnessError(f"invalid metadata {unit.metadata_path}: {error}") from error
    if not isinstance(data, dict) or not REQUIRED_KEYS <= set(data) <= REQUIRED_KEYS | OPTIONAL_KEYS:
        raise HarnessError(
            f"invalid metadata {unit.metadata_path}: expected exactly {sorted(REQUIRED_KEYS)}"
            f" plus optional {sorted(OPTIONAL_KEYS)}"
        )
    if "directory" in data:
        directory = data["directory"]
        if (
            not isinstance(directory, str)
            or not directory
            or Path(directory).is_absolute()
            or ".." in Path(directory).parts
        ):
            raise HarnessError(f"invalid metadata {unit.metadata_path}: directory must be a relative upstream path")
    if not all(isinstance(data[key], str) and data[key] for key in ("source", "ref")):
        raise HarnessError(f"invalid metadata {unit.metadata_path}: source and ref must be non-empty strings")
    if not isinstance(data["patches"], list) or not all(isinstance(item, str) and item for item in data["patches"]):
        raise HarnessError(f"invalid metadata {unit.metadata_path}: patches must be a list of paths")
    patch_root = unit.path if unit.path.is_dir() else unit.path.parent
    resolved_root = patch_root.resolve()
    for patch in data["patches"]:
        patch_path = Path(patch)
        if patch_path.is_absolute() or ".." in patch_path.parts:
            raise HarnessError(f"invalid metadata {unit.metadata_path}: invalid patch path {patch!r}")
        resolved = (patch_root / patch_path).resolve()
        try:
            resolved.relative_to(resolved_root)
        except ValueError:
            raise HarnessError(f"invalid metadata {unit.metadata_path}: patch escapes unit {patch!r}") from None
        if not resolved.is_file():
            raise HarnessError(f"invalid metadata {unit.metadata_path}: patch is not a file {patch!r}")
    checks = data["checks"]
    if not isinstance(checks, list) or not checks or not all(
        isinstance(command, list) and command and all(isinstance(arg, str) and arg for arg in command)
        for command in checks
    ):
        raise HarnessError(f"invalid metadata {unit.metadata_path}: checks must be a non-empty list of argument lists")
    return data


def commands_for(unit: Unit, checkout: Path, metadata: dict[str, object]) -> list[list[str]]:
    source = str(metadata["source"])
    ref = str(metadata["ref"])
    patches = [str(item) for item in metadata["patches"]]
    checks = [[str(arg) for arg in command] for command in metadata["checks"]]
    patch_root = unit.path if unit.path.is_dir() else unit.path.parent
    apply = ["git", "-C", str(checkout), "apply"]
    if "directory" in metadata:
        apply.append(f"--directory={metadata['directory']}")
    return [
        ["git", "clone", "--no-checkout", source, str(checkout)],
        ["git", "-C", str(checkout), "checkout", "--detach", ref],
        *[[*apply, str((patch_root / patch).resolve())] for patch in patches],
        *checks,
    ]


def check(unit: Unit) -> None:
    metadata = load_metadata(unit)
    with tempfile.TemporaryDirectory(prefix=f"pkg-check-{unit.name}-") as temporary:
        checkout = Path(temporary) / "upstream"
        commands = commands_for(unit, checkout, metadata)
        for index, command in enumerate(commands):
            cwd = checkout if index >= 2 + len(metadata["patches"]) else None
            print("+", " ".join(command), flush=True)
            try:
                subprocess.run(command, cwd=cwd, check=True)
            except OSError as error:
                effective_cwd = cwd if cwd is not None else Path.cwd()
                raise HarnessError(
                    f"failed to launch {' '.join(command)} in {effective_cwd}: {error}"
                ) from error


def list_units(root: Path) -> None:
    for unit in discover(root):
        state = "declared" if unit.metadata_path.is_file() else "undeclared"
        print(f"{unit.group}/{unit.path.name}\t{state}")


def inspect_build(root: Path, target: str) -> dict[str, set[str]]:
    def show(*paths: str):
        result = subprocess.run(
            ["nix", "derivation", "show", "--no-write-lock-file", *paths],
            cwd=root,
            check=True,
            stdout=subprocess.PIPE,
            text=True,
        )
        data = json.loads(result.stdout)
        # Newer Nix omits the store directory and wraps the derivations.
        return {Path(k).name: v for k, v in data.get("derivations", data).items()}

    builds = show(target)
    if len(builds) != 1:
        raise HarnessError(f"expected one derivation for {target}")
    path, drv = next(iter(builds.items()))
    print(f"{drv['system']} /nix/store/{path}")
    env = drv["env"]
    print("Explicit phases:", ", ".join(sorted(k for k in env if k.endswith("Phase") and env[k])) or "none")
    if "inputs" in drv:
        inputs = {key: request["outputs"] for key, request in drv["inputs"]["drvs"].items()}
        sources = drv["inputs"]["srcs"]
    else:
        inputs = {Path(key).name: outputs for key, outputs in drv["inputDrvs"].items()}
        sources = drv["inputSrcs"]
    children = show(*(f"/nix/store/{key}" for key in inputs)) if inputs else {}
    # Fixed-output fetchers can change recipes without invalidating their consumers.
    paths = {"package": set()}
    for source in sources:
        filename = Path(source).name
        paths.setdefault("source:" + filename.split("-", 1)[1], set()).add(filename)
    for key, child in [(path, drv), *children.items()]:
        if key == path:
            name, outputs = "package", drv["outputs"]
        else:
            name = child["env"].get("pname") or child.get("name") or key.split("-", 1)[1].removesuffix(".drv")
            outputs = inputs[key]
        for output in outputs:
            value = child["outputs"][output].get("path") or child["env"].get(output)
            if not value:
                raise HarnessError(f"unknown output path: {key}:{output}")
            paths.setdefault(name, set()).add(Path(value).name)
    return paths


def audit(root: Path, args: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="pkg-audit", description="Inspect Nix outputs and direct build inputs without building."
    )
    parser.add_argument("target", help="package name or full flake attribute, e.g. packages.aarch64-darwin.tinytype")
    parser.add_argument("--against", metavar="DRV", help="baseline .drv path printed before editing")
    parser.add_argument(
        "--expect-stable",
        action="append",
        default=[],
        metavar="NAME",
        help="fail if this input or 'package' changes or is absent (repeatable)",
    )
    options = parser.parse_args(args)
    if options.against and not (options.against.startswith("/nix/store/") and options.against.endswith(".drv")):
        parser.error("--against expects a /nix/store/...drv path")
    if options.expect_stable and not options.against:
        parser.error("--expect-stable requires --against")
    before = inspect_build(root, options.against) if options.against else {}
    after = inspect_build(root, f".#{options.target}")
    for name in sorted(before.keys() | after.keys()):
        state = ""
        if before:
            state = "stable" if before.get(name) == after.get(name) else "changed"
        print(state, name, *sorted(after.get(name, {"(removed)"})))
    failed = [name for name in options.expect_stable if name not in after or after[name] != before.get(name)]
    if failed:
        print("Changed or missing:", ", ".join(failed), file=sys.stderr)
    return int(bool(failed))


def main(argv: Sequence[str] | None = None) -> int:
    args = list(argv if argv is not None else sys.argv[1:])
    try:
        if not args:
            raise HarnessError("usage: pkg-list | pkg-check <unit> | pkg-audit <target>")
        root = repo_root()
        if args[0] == "pkg-audit":
            return audit(root, args[1:])
        if args[0] == "pkg-list" and len(args) == 1:
            list_units(root)
        elif args[0] == "pkg-check" and len(args) == 2:
            check(resolve_unit(root, args[1]))
        elif args[0] == "pkg-check":
            raise HarnessError("usage: pkg-check <unit>")
        else:
            raise HarnessError("usage: pkg-list | pkg-check <unit> | pkg-audit <target>")
        return 0
    except HarnessError as error:
        print(f"{args[0] if args else 'package-harness'}: {error}", file=sys.stderr)
        return 2
    except OSError as error:
        print(f"{args[0]}: {error}", file=sys.stderr)
        return 2
    except subprocess.CalledProcessError as error:
        print(f"{args[0]}: command failed with exit {error.returncode}: {' '.join(error.cmd)}", file=sys.stderr)
        return error.returncode or 1


if __name__ == "__main__":
    raise SystemExit(main())
