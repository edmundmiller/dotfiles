---
purpose: Index canonical repository documentation for humans and agents.
applies_to: Any task that needs architecture, workflow, or recovery context.
entrypoint: Read only the index section matching the task.
verification: Follow the linked canonical doc and run its named check.
update_when: A canonical doc is added, moved, or changes ownership.
---

# Docs

## Index

### Foundation

- [architecture.md](./architecture.md) — repo structure, module layout, hosts,
  packages, and deployment topology
- [install.md](./install.md) — bootstrap notes plus upstream nix-darwin,
  Lix, and Nix command references
- [validation.md](./validation.md) — everyday checks, comprehensive checks,
  platform boundaries, CI parity, and failure handling
- [mise.md](./mise.md) — project environments replacing direnv, tasks, and optional MCP access

### Agent references

- Root `AGENTS.md` routes tasks; the nearest nested `AGENTS.md` adds subsystem rules.
- [../AGENT_WORKFLOW.md](../AGENT_WORKFLOW.md) — canonical risk-gated workflow
- [agent-guardrails.md](./agent-guardrails.md) — shared safety, documentation,
  tooling, and landing rules
- [adr/0010-omp-ttsr-thin-agent-harness.md](./adr/0010-omp-ttsr-thin-agent-harness.md)
  — OMP-first thin-harness placement policy and TTSR migration gates
- [agents/unslop.md](./agents/unslop.md) — unslop pin, writing route, and
  adjacent slop-tool boundaries
- [agents/oxlint.md](./agents/oxlint.md) — default anti-slop Oxlint and
  opt-in TypeSafe Jev rules
- [agents/home-assistant-mcp.md](./agents/home-assistant-mcp.md) — existing Pi
  Home Assistant access, Casita evaluation, and Family Ops migration handoff
- [../.agents/skills/nix-darwin-reference/SKILL.md](../.agents/skills/nix-darwin-reference/SKILL.md)
  — Darwin/macOS Nix workflow; keep it out of global agent prompts

### Terminal workflows

- [Rex](../config/rex/README.md) documents task sessions and native jj workspaces.
- [jj-workspace-environments.md](./jj-workspace-environments.md) records startup
  benchmarks, environment preparation and the Clove/CoW comparison.
- [Herdr](../config/herdr/README.md) documents the native app, core,
  managed preferences and recovery boundaries.

### Runbooks

- [runbooks/README.md](./runbooks/README.md) — operational runbook index
- [runbooks/renovate.md](./runbooks/renovate.md) — self-hosted Renovate runner,
  dashboard, and expected PR shape

## Conventions

Follow the documentation contract in [agent-guardrails.md](./agent-guardrails.md).
Keep each doc small, linkable, and focused on one question: what exists, why
it exists, how it should evolve, or how to recover.
