# OpenCode module

Plugin caches under `~/.cache/opencode` are runtime-owned; don't manage them
from the module. MCP registrations in `opencode.jsonc` belong to the host
catalog `modules.agents.mcp`; see
[ADR 0013](../../../docs/adr/0013-host-owned-agent-mcp.md) for ownership.

Checks: `hey check modules/agents/opencode config/opencode` for managed wiring;
`uv run --with json5 --with tomlkit python -m unittest tests.test_agent_mcp`
for the MCP adapter.

Cache repair and restart change live state. Use them only for a confirmed
runtime fault, never as routine verification. For confirmed plugin-cache
corruption, the guarded repair is `hey opencode-update`, then a restart. A
tarball 404 can mean registry propagation, not corruption: check availability
before clearing caches.
