"""Register the mise environment hook in Claude's writable settings."""

import json
import pathlib
import sys

path = pathlib.Path(sys.argv[1])
# The form claude-stale-hook-cleanup.py prunes once the script is gone.
COMMAND = "$HOME/.claude/hooks/mise-env.sh"

try:
    data = json.loads(path.read_text(encoding="utf-8"))
except Exception:
    raise SystemExit(0)
if not isinstance(data, dict):
    raise SystemExit(0)

hooks = data.setdefault("hooks", {})
entries = hooks.setdefault("SessionStart", [])
registered = any(
    isinstance(hook, dict) and hook.get("command") == COMMAND
    for entry in entries
    if isinstance(entry, dict)
    for hook in entry.get("hooks") or []
)
if not registered:
    entries.append({"hooks": [{"type": "command", "command": COMMAND, "timeout": 5}]})
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
    path.chmod(0o600)
