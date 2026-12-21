---
purpose: Explain the OpenCode config source and deployed runtime paths.
applies_to: Maintaining config/opencode or diagnosing its managed runtime state.
entrypoint: Edit opencode.jsonc, then use modules/agents/opencode/default.nix.
verification: Rebuild and inspect ~/.config/opencode.
update_when: OpenCode config, XDG paths, or plugin ownership changes.
---

# OpenCode configuration

This directory contains configuration for OpenCode V2, installed as `opencode`.

## Structure

### Managed by Nix (via symlinks)

- `opencode.jsonc` - Server configuration, seeded once as a writable bootstrap
- `cli.json` - Terminal settings (theme, scrolling, keybinds), seeded once
- `config/agents/core.md` - Global instructions deployed as `AGENTS.md`
- `command/` - Slash commands

Shared OpenCode skills are discovered from `~/.agents/skills/`; explicit
OpenCode-only skills use `~/.config/opencode/skills/`.

## Plugin Management

On macOS, the module deploys the native desktop plugins `pr-status` and
BetterUI 0.7.3 to `~/Library/Application Support/rune-opencode/plugins/`.
BetterUI requires desktop plugin contract 1.22, provided by OpenCode Dev
build 1547. The app asks for native trust approval; BetterUI requests
`server-write` to send card answers to the current chat. Submitted form
values reach that chat's model, so do not enter secrets into cards.

BetterUI's upstream skill is installed only to
`~/.config/opencode/skills/betterui/`, after the shared skills activation
replaces that directory. The plugin and skill use the same pinned release.

These desktop plugins are separate from server plugins registered in
`opencode.jsonc`. V1 plugins (DCP, smart-title, the old `tool/` scripts) were
removed; restore them from Git history only after porting to the V2 plugin API.

### Plugin Cache & Updates

OpenCode caches npm plugins in `~/.cache/opencode/node_modules/`. Plugins using
`@latest` don't auto-update; clearing the cache forces fresh installs on next
launch.

Clear the cache explicitly when a plugin update requires fresh resolution:

```bash
hey opencode-update   # Clear cache only
# Then restart OpenCode
```

**What gets cleared:**

- `~/.cache/opencode/node_modules/` - Installed plugins
- `~/.cache/opencode/bun.lock` - Lock file (forces fresh resolution)

The command preserves downloaded model configs and the plugin list.

## After System Rebuild

After `hey re`, managed config, `AGENTS.md`, agents, and commands update through
Home Manager. Plugin cache contents remain untouched unless
`hey opencode-update` is run.

## Development

1. Edit files in `~/.config/dotfiles/config/opencode/`.
2. Apply the requested host change with `hey re` without another approval.
3. New hosts receive the seeded files; existing writable files are not replaced.
   OpenCode reloads config edits without a restart.
