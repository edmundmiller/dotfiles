"""Reconcile local development exclusions without editing Spotlight's database."""

import argparse
import ctypes as c
import json
import os
from pathlib import Path
import subprocess
import sys
import time


UTF8 = 0x08000100  # kCFStringEncodingUTF8


class LostExclusions(RuntimeError):
    """Stop writing if an update dropped another Privacy entry."""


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
            (self.cf, "CFGetTypeID", c.c_ulong, [c.c_void_p]),
            (self.cf, "CFArrayGetTypeID", c.c_ulong, []),
            (self.cf, "CFStringGetTypeID", c.c_ulong, []),
            (self.cf, "CFStringGetLength", c.c_long, [c.c_void_p]),
            (self.cf, "CFStringGetCString", c.c_ubyte,
             [c.c_void_p, c.c_char_p, c.c_long, c.c_uint32]),
            (self.cf, "CFRelease", None, [c.c_void_p]),
            (self.md, "_MDCopyExclusionList", c.c_void_p, []),
            (self.md, "_MDSetExclusion", c.c_int, [c.c_void_p, c.c_ubyte]),
        ]:
            function = getattr(library, name)
            function.restype = result
            function.argtypes = arguments
        self.paths = self.exclusions()

    def exclusions(self):
        for delay in (0, 0.1, 0.2):
            if delay:
                time.sleep(delay)
            exclusions = self.md._MDCopyExclusionList()
            if exclusions:
                break
        else:
            raise RuntimeError("Spotlight returned no exclusion list; retry later")
        try:
            if self.cf.CFGetTypeID(exclusions) != self.cf.CFArrayGetTypeID():
                raise RuntimeError("Expected a Spotlight exclusion array")
            paths = set()
            for i in range(self.cf.CFArrayGetCount(exclusions)):
                entry = self.cf.CFArrayGetValueAtIndex(exclusions, i)
                if not entry or self.cf.CFGetTypeID(entry) != self.cf.CFStringGetTypeID():
                    raise RuntimeError("Expected a Spotlight exclusion string")
                # At most three UTF-8 bytes per UTF-16 code unit, plus NUL.
                buf = c.create_string_buffer(3 * self.cf.CFStringGetLength(entry) + 1)
                if not self.cf.CFStringGetCString(entry, buf, len(buf), UTF8):
                    raise RuntimeError("Cannot decode Spotlight exclusion")
                paths.add(buf.value.decode())
            return paths
        finally:
            self.cf.CFRelease(exclusions)

    def contains(self, path):
        if path in self.paths:
            return True
        # Spotlight can return the on-disk spelling on case-insensitive APFS.
        # Never equate distinct directories on case-sensitive volumes.
        for entry in self.paths:
            if entry.rstrip("/").casefold() == path.casefold():
                try:
                    if os.path.samefile(path, entry):
                        return True
                except OSError:
                    continue  # A stale Privacy entry cannot establish identity.
        return False

    def reconcile(self, path, *, check=False):
        path = str(path)
        if self.contains(path):
            return
        if check:
            raise RuntimeError(f"Spotlight exclusion missing: {path}")
        value = self.cf.CFStringCreateWithCString(None, path.encode(), UTF8)
        if not value:
            raise RuntimeError(f"Cannot encode Spotlight path: {path}")
        try:
            result = self.md._MDSetExclusion(value, True)
            if result != 0:
                raise RuntimeError(f"Spotlight rejected {path}: error {result}")
        finally:
            self.cf.CFRelease(value)
        after = self.exclusions()
        if missing := self.paths - after:
            raise LostExclusions(f"Spotlight entries disappeared adding {path}: {sorted(missing)}")
        self.paths = after
        if not self.contains(path):
            raise RuntimeError(f"Spotlight did not retain exclusion: {path}")


def indexed_count(path):
    try:
        count = subprocess.check_output(
            ["/usr/bin/mdfind", "-count", "-onlyin", str(path),
             'kMDItemContentTypeTree == "public.item"'], text=True, timeout=15,
        ).strip()
    except (OSError, subprocess.SubprocessError) as error:
        raise RuntimeError(f"Cannot count Spotlight results for {path}: {error}") from error
    if not count.isdecimal():
        raise RuntimeError(f"Invalid mdfind count for {path}: {count!r}")
    return int(count)


def backup_excluded(path):
    state = subprocess.check_output(
        ["/usr/bin/tmutil", "isexcluded", str(path)], text=True,
        env=os.environ | {"LC_ALL": "C"},
    ).split()
    if not state or state[0] not in ("[Excluded]", "[Included]"):
        raise RuntimeError(f"Unexpected tmutil exclusion status for {path}: {state!r}")
    return state[0] == "[Excluded]"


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
    parser.add_argument(
        "--check", action="store_true",
        help="verify exclusions and count Spotlight results without making changes",
    )
    args = parser.parse_args()
    if sys.platform != "darwin":
        parser.error("macOS is required")
    manifest = json.loads(args.manifest.read_text())
    spotlight_paths = existing_paths(manifest["spotlight"])
    backup_paths = existing_paths(manifest["timeMachine"])
    failures = []
    try:
        spotlight = Spotlight() if spotlight_paths else None
    except (OSError, AttributeError, RuntimeError) as error:
        failures.append(f"Spotlight API unavailable: {error}")
        spotlight_paths = []
    for path in spotlight_paths:
        try:
            spotlight.reconcile(path, check=args.check)
            if args.check:
                count = indexed_count(path)
                print(f"Spotlight excluded: {path} (still indexed: {count})")
                if count:
                    failures.append(
                        f"{path}: allow de-indexing to finish, then rerun --check; "
                        "if results persist, inspect System Settings > Spotlight > Search Privacy"
                    )
            else:
                print(f"Spotlight excluded: {path}")
        except LostExclusions as error:
            failures.append(str(error))
            break
        except RuntimeError as error:
            failures.append(str(error))
    for path in backup_paths:
        try:
            excluded = backup_excluded(path)
            if not excluded and not args.check:
                # Sticky exclusions follow the inode and cover descendants;
                # no Full Disk Access or privileged fixed-path plist edit.
                subprocess.run(["/usr/bin/tmutil", "addexclusion", str(path)], check=True)
                excluded = backup_excluded(path)
            if not excluded:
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
