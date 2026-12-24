"""Persistent, operator-owned uncertainty fence for NUC repair writes."""
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re

from fixture_driver import sync_fixture_receipt


class RepairWriteJournal:
    """One stable, private existing directory; local disks cannot fence other runners."""

    def __init__(self):
        configured = os.environ.get("NUC_REPAIR_JOURNAL_DIR")
        if not configured:
            raise ValueError("NUC_REPAIR_JOURNAL_DIR is required for repair writes")
        self.root = Path(configured).resolve(strict=True)
        info = self.root.stat()
        if not self.root.is_dir() or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("NUC repair journal must be an existing private directory owned by the caller")

    @contextmanager
    def slot(self, run, operation, expected_sha):
        identity = run["id"], run["run_attempt"]
        if (not all(type(n) is int and n > 0 for n in identity) or not re.fullmatch(r"[0-9a-f]{40}", expected_sha)
                or not re.fullmatch(r"[a-z-]+", operation)):
            raise ValueError("Invalid NUC repair journal identity")
        key = f"edmundmiller/dotfiles/{identity[0]}/{identity[1]}/{operation}/{expected_sha}"
        stem = hashlib.sha256(key.encode()).hexdigest()
        path = self.root / (stem + ".json")
        with (self.root / (stem + ".lock")).open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            state = json.loads(path.read_text()) if path.exists() else None
            if state is not None and (not isinstance(state, dict) or state.get("key") != key):
                raise ValueError("NUC repair journal identity mismatch")
            yield key, state, lambda **data: sync_fixture_receipt(path, {"key": key, **data})

    def write_once(self, run, operation, sha, send, validate):
        """Persist intent before send and a validated receipt afterwards, without replay."""
        with self.slot(run, operation, sha) as (key, state, save):
            if state is not None:
                if state.get("phase") == "confirmed" and validate(state.get("result")):
                    return state["result"]
                raise ValueError(f"NUC repair write is terminal-unknown; do not replay: {key}")
            save(phase="unknown")
            try:
                result = send()
                if not validate(result):
                    raise ValueError("Missing write receipt")
            except (ValueError, OSError, KeyError, TypeError):
                raise ValueError(f"NUC repair write is terminal-unknown; do not replay: {key}") from None
            save(phase="confirmed", result=result)
            return result
