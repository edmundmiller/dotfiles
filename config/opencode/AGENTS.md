# OpenCode sources

`opencode.jsonc` and `cli.json` here are seed templates; after first
activation OpenCode owns the live copies. Server settings go in
`opencode.jsonc`; terminal settings (theme, scrolling, keybinds) go in
`cli.json`. Shared skills use `~/.agents/skills`; targeted skills use
`~/.config/opencode/skills`.

The host catalog `modules.agents.mcp` owns `mcp.servers` registrations.
Edit host registrations in the host configuration, not this bootstrap template.
See [ADR 0013](../../docs/adr/0013-host-owned-agent-mcp.md) for ownership and
`uv run --with json5 --with tomlkit python -m unittest tests.test_agent_mcp`
for the focused adapter check.

There are no local tools or plugins. Add one only with explicit deployment
wiring and registration.

Run `hey check config/opencode modules/agents/opencode` for source and deployment
changes. Cache deletion and activation are live repairs, not config validation.
