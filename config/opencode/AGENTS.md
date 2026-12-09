# OpenCode sources

`modules/agents/opencode/` seeds writable
`~/.config/opencode/opencode.jsonc` and `cli.json` once, then leaves them to
OpenCode. Server settings go in `opencode.jsonc`; terminal settings (theme,
scrolling, keybinds) go in `cli.json`. The module manages
`command/` as read-only links. Core instructions come from
`config/agents/core.md`. Shared skills use `~/.agents/skills`; targeted skills use
`~/.config/opencode/skills`.

The host catalog `modules.agents.mcp` owns `mcp.servers` registrations through
the shared reconciler, preserving unrelated settings and runtime-owned auth.
Edit host registrations in the host configuration, not this bootstrap template.
See [ADR 0013](../../docs/adr/0013-host-owned-agent-mcp.md) for ownership and
`uv run --with json5 --with tomlkit python -m unittest tests.test_agent_mcp`
for the focused adapter check.

There are no local tools or plugins. Add one only with explicit deployment
wiring and registration.

Run `hey check config/opencode modules/agents/opencode` for source and deployment
changes. Cache deletion and activation are live repairs, not config validation.
