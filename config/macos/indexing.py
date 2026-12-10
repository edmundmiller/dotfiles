"""Reconcile local development exclusions without editing Spotlight's database."""

import argparse
import ctypes as c
import json
import os
from pathlib import Path
import subprocess
import sys


class Spotlight:
    """CoreServices SPI used by Search Privacy; fail visibly if Apple changes it.

    ABI and read-back pattern:
    https://github.com/screenpipe/screenpipe/blob/main/crates/screenpipe-core/src/paths.rs
    .metadata_never_index does not reliably exclude ordinary folders on modern
    macOS. Direct VolumeConfiguration.plist edits are protected and may not notify
    mds. Do not fall back to either, or disable SIP or volume-wide indexing.
    """

    def __init__(self):
        self.cf = c.CDLL(
            "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
        )
        self.md = c.CDLL(
            "/System/Library/Frameworks/CoreServices.framework/CoreServices"
        )
        for library, name, result, arguments in [
            (self.cf, "CFStringCreateWithCString", c.c_void_p,
             [c.c_void_p, c.c_char_p, c.c_uint32]),
            (self.cf, "CFArrayGetCount", c.c_long, [c.c_void_p]),
            (self.cf, "CFArrayGetValueAtIndex", c.c_void_p,
             [c.c_void_p, c.c_long]),
            (self.cf, "CFEqual", c.c_ubyte, [c.c_void_p, c.c_void_p]),
            (self.cf, "CFRelease", None, [c.c_void_p]),
            (self.md, "_MDCopyExclusionList", c.c_void_p, []),
            (self.md, "_MDSetExclusion", c.c_int, [c.c_void_p, c.c_ubyte]),
        ]:
            function = getattr(library, name)
            function.restype = result
            function.argtypes = arguments

    def contains(self, path):
        exclusions = self.md._MDCopyExclusionList()
        if not exclusions:
            raise RuntimeError("Spotlight returned no exclusion list; retry later")
        try:
            return any(
                self.cf.CFEqual(path, self.cf.CFArrayGetValueAtIndex(exclusions, i))
                for i in range(self.cf.CFArrayGetCount(exclusions))
            )
        finally:
            self.cf.CFRelease(exclusions)

    def reconcile(self, path, *, check=False, excluded=True):
        value = self.cf.CFStringCreateWithCString(None, str(path).encode(), 0x08000100)
        if not value:
            raise RuntimeError(f"Cannot encode Spotlight path: {path}")
        try:
            if self.contains(value) != excluded:
                if check:
                    raise RuntimeError(f"Spotlight exclusion missing: {path}")
                result = self.md._MDSetExclusion(value, excluded)
                if result != 0:
                    raise RuntimeError(f"Spotlight rejected {path}: error {result}")
                if self.contains(value) != excluded:
                    raise RuntimeError(f"Spotlight did not retain exclusion: {path}")
        finally:
            self.cf.CFRelease(value)


def existing_paths(paths):
    result = set()
    for raw in paths:
        path = Path(raw)
        if not path.is_absolute():
            raise ValueError(f"Exclusion must be absolute: {path}")
        if path.is_dir():
            result.add(path.resolve(strict=True))
    return [path for path in sorted(result) if not any(parent in result for parent in path.parents)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--check", action="store_true", help="verify without changing exclusions")
    args = parser.parse_args()
    if sys.platform != "darwin":
        parser.error("macOS is required")
    manifest = json.loads(args.manifest.read_text())
    spotlight_paths = existing_paths(manifest["spotlight"])
    backup_paths = existing_paths(manifest["timeMachine"])
    failures = []
    try:
        spotlight = Spotlight() if spotlight_paths else None
    except (OSError, AttributeError) as error:
        failures.append(f"Spotlight API unavailable: {error}")
        spotlight_paths = []
    for path in spotlight_paths:
        try:
            spotlight.reconcile(path, check=args.check)
            print(f"Spotlight excluded: {path}")
            if args.check:
                count = subprocess.check_output(
                    ["/usr/bin/mdfind", "-count", "-onlyin", str(path),
                     'kMDItemFSName == "*"'], text=True,
                ).strip()
                if count != "0":
                    raise RuntimeError(
                        f"{path}: {count} Spotlight results remain; allow de-indexing to finish"
                    )
        except (RuntimeError, subprocess.CalledProcessError) as error:
            failures.append(str(error))
    for path in backup_paths:
        try:
            if not args.check:
                # Sticky exclusions follow the inode and cover descendants;
                # no Full Disk Access or privileged fixed-path plist edit.
                subprocess.run(["/usr/bin/tmutil", "addexclusion", str(path)], check=True)
            state = subprocess.check_output(
                ["/usr/bin/tmutil", "isexcluded", str(path)], text=True,
                env=os.environ | {"LC_ALL": "C"},
            )
            if not state.startswith("[Excluded]"):
                raise RuntimeError(f"Time Machine exclusion missing: {path}")
            print(f"Time Machine excluded: {path}")
        except (RuntimeError, subprocess.CalledProcessError) as error:
            failures.append(str(error))
    if failures:
        raise RuntimeError("\n".join(failures))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, AttributeError, RuntimeError) as error:
        sys.exit(f"macos-dev-exclusions: {error}")
