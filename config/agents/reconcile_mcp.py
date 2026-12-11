#!/usr/bin/env -S uv run --script
# /// script
# dependencies = ["json5", "tomlkit"]
# ///
"""Render and reconcile host-owned MCP servers without owning agent state."""

import argparse
import json
import os
from pathlib import Path
import tempfile

import json5
import tomlkit


TARGETS = {
    "pi": (".pi/agent/mcp.json", ("mcpServers",)),
    "claude": (".claude.json", ("mcpServers",)),
    "codex": (".codex/config.toml", ("mcp_servers",)),
    "opencode": (".config/opencode/opencode.jsonc", ("mcp", "servers")),
    "amp": (".config/amp/settings.json", ("amp.mcpServers",)),
}

# Former shared catalog names, including definitions now owned only by Seqeratop.
# Clean first-adoption configs too, before a managed-state file exists.
LEGACY_SERVERS = {
    "avoma",
    "hex",
    "homeassistant",
    "linear",
    "openaiDeveloperDocs",
    "rocketlane",
    "screen-studio",
    "seqera",
    "superlogical",
}


def render(agent, server):
    if server["transport"] == "stdio":
        if agent == "opencode":
            return {
                "type": "local",
                "command": [server["command"], *server["args"]],
                "environment": server["env"],
            }
        result = {
            "command": server["command"],
            "args": server["args"],
            "env": server["env"],
        }
        if agent == "claude":
            result["type"] = "stdio"
    else:
        result = {"url": server["url"]}
        if agent in {"claude", "opencode"}:
            result["type"] = "remote" if agent == "opencode" else "http"
        token = server["bearerTokenEnv"]
        token_command = server.get("bearerTokenCommand")
        if agent == "claude" and token_command:
            # Claude runs this at connect time, so no inherited env is needed.
            result["headersHelper"] = (
                """printf '{"Authorization":"Bearer %s"}' "$("""
                + token_command
                + ')"'
            )
        elif token:
            if agent == "codex":
                result["bearer_token_env_var"] = token
            else:
                reference = (
                    "{env:" + token + "}" if agent == "opencode" else "${" + token + "}"
                )
                result["headers"] = {"Authorization": "Bearer " + reference}
                if agent == "opencode":
                    result["oauth"] = False
    deny = server.get("denyTools") or []
    if agent == "codex" and deny:
        result["disabled_tools"] = deny
    if agent == "pi":
        result["exposure"] = server.get("piExposure") or "codemode"
        exposure = {
            **(server.get("piToolExposure") or {}),
            **{tool: "hidden" for tool in deny},
        }
        if exposure:
            result["toolExposure"] = exposure
        if server.get("description"):
            result["description"] = server["description"]
    return result


# Agents without a per-server tool filter block tools in a top-level list.
DENY_LISTS = {
    "claude": (".claude/settings.json", ("permissions", "deny")),
    "opencode": (None, ("permissions",)),
    "amp": (None, ("amp.tools.disable",)),
}


def deny_entry(agent, server, tool):
    if agent == "opencode":
        return {"action": f"{server}_{tool}", "resource": "*", "effect": "deny"}
    return f"mcp__{server}__{tool}"


def apply_deny(data, keys, previous, desired):
    cursor = data
    for key in keys[:-1]:
        cursor = cursor.setdefault(key, {})
    entries = [
        entry
        for entry in cursor.get(keys[-1], [])
        if entry not in previous and entry not in desired
    ]
    if entries or desired or keys[-1] in cursor:
        cursor[keys[-1]] = entries + desired


def write_atomic(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", dir=path.parent, delete=False
        ) as handle:
            temporary = Path(handle.name)
            os.chmod(temporary, 0o600)
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def reconcile(home, manifest, dry_run=False, detach_store_links=False):
    state_path = home / ".local/state/agents/mcp-managed.json"
    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    plans = []
    extra_writes = []
    previous_deny = state.get("deny", {})
    pending_deny = {}
    managed_deny = {}
    # Reconcile removed agents too, so disabling a target removes only our entries.
    # State from a removed runtime (e.g. OMP) has no target left to clean; drop it.
    for agent in sorted(set(manifest["agents"]) | (set(state) & set(TARGETS))):
        relative, keys = TARGETS[agent]
        path = home / relative
        if agent == "amp" and path.with_suffix(".jsonc").exists():
            if path.exists():
                raise ValueError(
                    "Both Amp settings.json and settings.jsonc exist; resolve the ambiguity first"
                )
            path = path.with_suffix(".jsonc")
        if path.is_symlink() and not str(path.resolve()).startswith("/nix/store/"):
            raise ValueError(f"Refusing non-Nix config symlink: {path}")
        content = path.read_text() if path.exists() else ""
        try:
            data = (
                (
                    tomlkit.parse(content)
                    if agent == "codex"
                    else json5.loads(content, allow_duplicate_keys=False)
                )
                if content
                else {}
            )
        except ValueError:
            raise ValueError(
                f"Invalid {agent} configuration: {path}. No configs updated."
            ) from None
        desired = {
            name: render(agent, server)
            for name, server in manifest["servers"].items()
            if agent in manifest["agents"]
            and server["enable"]
            and agent not in server["excludeAgents"]
        }
        # On first adoption, catalog names migrate old agent-specific definitions.
        owned = set(state.get(agent, []))
        if agent in manifest["agents"]:
            owned.update(manifest["servers"])
            owned.update(LEGACY_SERVERS)
        cursor = data
        for key in keys:
            if key not in cursor:
                cursor[key] = {}
            cursor = cursor[key]
        for name in owned:
            cursor.pop(name, None)
        cursor.update(desired)
        if agent == "pi":
            data["autoEnableCodemode"] = True
        old_deny = previous_deny.get(agent, [])
        new_deny = [
            deny_entry(agent, name, tool)
            for name, server in sorted(manifest["servers"].items())
            if name in desired
            for tool in server.get("denyTools") or []
        ]
        if agent in DENY_LISTS and (old_deny or new_deny):
            deny_relative, deny_keys = DENY_LISTS[agent]
            if deny_relative is None:
                apply_deny(data, deny_keys, old_deny, new_deny)
            else:
                deny_path = home / deny_relative
                if deny_path.is_symlink():
                    raise ValueError(f"Refusing config symlink: {deny_path}")
                deny_old = deny_path.read_text() if deny_path.exists() else ""
                try:
                    settings = json5.loads(deny_old) if deny_old else {}
                except ValueError:
                    raise ValueError(
                        f"Invalid {agent} configuration: {deny_path}. No configs updated."
                    ) from None
                apply_deny(settings, deny_keys, old_deny, new_deny)
                extra_writes.append(
                    (deny_path, deny_old, json.dumps(settings, indent=2) + "\n")
                )
            pending_deny[agent] = old_deny + [e for e in new_deny if e not in old_deny]
            if new_deny:
                managed_deny[agent] = new_deny
        output = (
            tomlkit.dumps(data)
            if agent == "codex"
            else json.dumps(data, indent=2) + "\n"
        )
        managed = sorted(manifest["servers"]) if agent in manifest["agents"] else []
        plans.append((agent, path, content, output, owned, managed))
    if detach_store_links:
        for _, path, old, _, _, _ in plans:
            if path.is_symlink() and not dry_run:
                write_atomic(path, old)
        return
    if dry_run:
        return [
            str(path)
            for _, path, old, new, _, _ in plans
            if old != new or path.is_symlink()
        ] + [str(path) for path, old, new in extra_writes if old != new]
    if not plans:
        return
    # Retain ownership before updating configs, allowing interrupted runs to retry deletions.
    pending = {agent: sorted(owned) for agent, _, _, _, owned, _ in plans}
    if pending_deny:
        pending["deny"] = pending_deny
    write_atomic(state_path, json.dumps(pending, indent=2) + "\n")
    for _, path, old, new, _, _ in plans:
        if old != new or path.is_symlink():
            write_atomic(path, new)
    for path, old, new in extra_writes:
        if old != new:
            write_atomic(path, new)
    final = {
        agent: names
        for agent, _, _, _, _, names in plans
        if agent in manifest["agents"]
    }
    if managed_deny:
        final["deny"] = managed_deny
    write_atomic(state_path, json.dumps(final, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--detach-store-links", action="store_true")
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    changed = reconcile(
        args.home,
        json.loads(args.manifest.read_text()),
        args.dry_run,
        args.detach_store_links,
    )
    if args.dry_run:
        print(json.dumps({"would_change": changed}))


if __name__ == "__main__":
    main()
