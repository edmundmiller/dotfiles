"""Keep verified, host-local versions of native agent transcripts. Requires Python 3.14."""

import hashlib
import os
import tempfile
from compression import zstd
from pathlib import Path


def archive_trace(source: Path, destination: Path) -> bool | None:
    before = source.stat()
    data = source.read_bytes()
    after = source.stat()
    if after.st_mtime_ns != before.st_mtime_ns or after.st_size != before.st_size or len(data) != before.st_size:
        raise ValueError("changing transcript")
    if not data:
        return None
    digest = hashlib.sha256(data).hexdigest()
    target = destination / f"{digest}.zst"
    compressed = source.suffix == ".zst"
    if target.exists():
        existing = target.read_bytes()
        if (existing if compressed else zstd.decompress(existing)) != data:
            raise ValueError("existing snapshot failed verification")
        return False

    destination.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=destination, delete_on_close=False) as tmp:
        tmp.write(data if compressed else zstd.compress(data))
        tmp.close()
        stored = Path(tmp.name).read_bytes()
        decoded = zstd.decompress(stored)
        if (stored if compressed else decoded) != data:
            raise ValueError("archive verification failed")
        os.utime(tmp.name, ns=(before.st_atime_ns, before.st_mtime_ns))
        os.replace(tmp.name, target)
    return True


def main() -> int:
    os.umask(0o077)
    home = Path.home()
    archive = home / ".local/share/agent-traces/archive"
    roots = {
        "pi": home / ".pi/agent/sessions",
        "codex": home / ".codex/sessions",
        "codex-archived": home / ".codex/archived_sessions",
        "claude-code": home / ".claude/projects",
        "amp-cache": home / ".local/share/amp/threads",
    }
    failed = 0

    def scan_error(error: OSError) -> None:
        nonlocal failed
        failed += 1
        print(f"{name}: {error.strerror}")

    for name, root in roots.items():
        if not root.exists():
            continue
        suffixes = (".json",) if name == "amp-cache" else (".jsonl", ".jsonl.zst")
        added = found = 0
        for directory, _, files in root.walk(on_error=scan_error):
            for filename in files:
                path = directory / filename
                if not filename.endswith(suffixes) or path.is_symlink() or not path.is_file():
                    continue
                try:
                    result = archive_trace(path, archive / name / path.relative_to(root))
                    if result is not None:
                        found += 1
                        added += result
                except (OSError, ValueError, zstd.ZstdError) as error:
                    print(f"{name}: {type(error).__name__}, retry next run")
                    failed += 1
        print(f"{name}: {found} found, {added} added")
    return int(failed != 0)


if __name__ == "__main__":
    raise SystemExit(main())
