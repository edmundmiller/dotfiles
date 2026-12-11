# Dotfiles

macOS and NixOS configuration managed with Nix, plus Arch/Omarchy on Meshify.
Finish the requested local work, including failures your change causes. Make
routine decisions yourself; ask only when an open choice changes the outcome or
the authority needed.

At session start, run `mise run agent:context` once from the repository root
(`./bin/hey.d/agent/context` without mise) and read the host guide it names
before host operations. `FLAKE_HOST` selects a deployment target, never the
executor.

Precedence: explicit user instructions, then the nearest scoped `AGENTS.md`,
then its parents. Scope follows the behavior's owner: read the owner's guide
when changing its callers or deployment wiring.

## Authority

- A request to change the user's machines authorizes the rebuilds,
  activation, package installs and service restarts it needs. Leave unrelated
  pending drift alone. Stop only for a password or credential you cannot
  satisfy, named in one line. Publication, secret rotation, destructive
  cleanup and out-of-scope changes need their own authorization.
- NUC deployments preserve Home Assistant. A systemd HA reload restarts HA; an
  HA restart needs the operator's explicit approval for that deployment. See
  [HA deployment safety](docs/runbooks/deploy-nuc.md#ha-preservation-and-configuration-reloads).
- Publication is main-first: affected local checks, a normal push to main,
  then hosted CI ([runbook](docs/runbooks/candidate-ci.md)). Never bypass a
  rejected push.
- Use `hey` for guarded operations: `hey re` (Darwin), `hey nuc`,
  `hey skills-update`, `hey skills-sync`. Load the `hey-rebuilds` skill before
  any rebuild. Activate hosts only from the main checkout.
- Edit repository sources, not generated files or Nix store links. Keep
  decrypted secrets out of Git, logs, command arguments and Nix output.

## Checks

`hey check path...` validates task-owned paths in a disposable snapshot;
`hey check --help` lists the other modes, and `pkg-check <unit>` covers carried
upstream packages. Repair failures your change causes, report unrelated or
unavailable checks honestly, and rerun checks after changing their inputs.

When the operator corrects an agent, add a check, lint or test that catches
the mistake (`tests/test_agent_rules.py`, `ast-grep/`), not more prose here.

## Routes

- Issues: `br` ([tracker](docs/agents/issue-tracker.md)). Domain terms:
  [CONTEXT.md](CONTEXT.md) and [ADRs](docs/adr/).
- Agent configuration: [config/agents](config/agents/AGENTS.md); skills:
  [skills](skills/AGENTS.md) and `.agents/skills/`.
- User-visible prose: the [unslop](skills/catalog/unslop/SKILL.md) skill.
- Hosts: [guardrails](docs/agent-guardrails.md) and the host's scoped guide.
- Multi-session handoff or landing: [workflow](AGENT_WORKFLOW.md).
- Retired files and bindings: `git log --all --diff-filter=D --oneline -- <path>`,
  then `git show <sha>^:<path>`. History does not authorize restoring them.
