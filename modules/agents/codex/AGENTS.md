# Codex module

Keep both the Nix CLI and the daemon's standalone binary under
`~/.codex/packages/standalone`, with Nix first on PATH; NUC needs read access
to the standalone tree for Bubblewrap.

- Seqera MCP OAuth is user-managed (`codex mcp login seqera`).
- `homeassistant` uses `bearerTokenEnv = "HASS_TOKEN"`; `codex-ha` injects it
  via `op run`. HA proof is a fresh read-only `codex-ha` read of
  `homeassistant://assist/context-snapshot`.
- Filesystem/network profiles do not constrain MCP, hooks, plugins or browser.
- Live OAuth, HA reads and pairing don't substitute for
  `tests.test_codex_model_config` and `tests.test_agent_mcp`.
