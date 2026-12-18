"""Keep Meshify's local MCP settings and shared agent instructions in sync."""

import json
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

home = Path.home()
restore = sys.argv[1] == "restore"
shim = sys.argv[2]


def write(path, text):
    if not restore:
        sys.exit(f"Hypr Computer configuration drift: {path}")
    if path.is_symlink():
        sys.exit(f"Refusing to replace a custom link: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as temp:
        temp.write(text)
    Path(temp.name).replace(path)


for filename, key in (
    (".config/amp/settings.json", "amp.mcpServers"),
    (".pi/agent/mcp.json", "mcpServers"),
    (".gemini/config/mcp_config.json", "mcpServers"),
):
    path = home / filename
    raw = path.read_text() if path.exists() else ""
    config = json.loads(raw) if raw.strip() else {}
    servers = config.setdefault(key, {})
    entry = servers.setdefault("hypr-computer", {})
    if entry.get("command") != shim:
        entry["command"] = shim
        write(path, json.dumps(config, indent=2, ensure_ascii=False) + "\n")

skill = Path("skills/using-hypr-computer/SKILL.md")
source = (Path(__file__).parent / skill).read_text()
target = home / ".agents" / skill
if not target.exists() or target.read_text() != source:
    write(target, source)

start = "<!-- meshify:hypr-computer -->"
end = "<!-- /meshify:hypr-computer -->"
guide = Path(__file__).with_suffix(".md").read_text().strip()
block = f"{start}\n{guide}\n{end}"
shared = home / ".agents/AGENTS.md"
for path in (
    shared,
    home / ".config/AGENTS.md",
    home / ".codex/AGENTS.md",
    home / ".config/opencode/AGENTS.md",
    home / ".pi/agent/AGENTS.md",
    home / ".gemini/config/AGENTS.md",
):
    # Follow Omarchy's shared layout without displacing independent Codex rules.
    if path != shared and not path.exists() and not path.is_symlink() and restore:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.symlink_to(shared)
        continue
    text = path.read_text() if path.exists() else ""
    if start in text or end in text:
        if (
            text.count(start) != 1
            or text.count(end) != 1
            or text.index(start) > text.index(end)
        ):
            sys.exit(f"Ambiguous Hypr Computer instructions: {path}")
        updated = text[: text.index(start)] + block + text[text.index(end) + len(end) :]
    else:
        updated = text + ("\n\n" if text else "") + block + "\n"
    if updated != text:
        write(path, updated)
