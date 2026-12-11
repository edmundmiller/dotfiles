# Codex module

Nix/Home Manager owns the foreground CLI. The remote-control daemon uses a
separate official-installer binary under `~/.codex/packages/standalone`. Keep
both installations and Nix's PATH precedence. NUC needs read access to the
standalone tree for bundled Bubblewrap.

## MCP and permissions

- Host catalog `modules.agents.mcp` owns MCP registrations
  ([ADR 0013](../../../docs/adr/0013-host-owned-agent-mcp.md)). Seqera OAuth is
  user-managed (`codex mcp login seqera`; inspect with `codex mcp get seqera`).
- Register `homeassistant` in the host catalog with
  `bearerTokenEnv = "HASS_TOKEN"`; `codex-ha` injects a child-only token via
  `op run`. Never put the token in config.
- HA integration proof is a fresh `codex-ha` read of
  `homeassistant://assist/context-snapshot` with action tools disabled.
- Trusted repository `.codex/config.toml` owns repository permissions; named
  `default_permissions` profiles use `:minimal = "read"` and explicit roots.
- Local filesystem/network profiles do not constrain MCP, hooks, plugins, or
  browser capabilities; scope those separately.

## Checks

`python3 -m unittest tests.test_codex_model_config` covers model/profile/config
contracts; `uv run --with json5 --with tomlkit python -m unittest
tests.test_agent_mcp` covers host registration. `codex features list` shows
effective live state, which may differ from the seed. Remote-control bootstrap,
pairing and recovery:
[NUC runbook](../../../docs/runbooks/deploy-nuc.md#codex-remote-control).
Live OAuth, HA reads, pairing and repair verify separate runtime paths and must
not substitute for either source check.
