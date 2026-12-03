---
purpose: Document HA agent access, Casita evaluation, and migration handoff limits.
applies_to: Home Assistant agent access and the planned move to Family Ops.
entrypoint: .pi/mcp.json
verification: Run pi mcp list --json and inspect the homeassistant entry.
update_when: HA access, Casita adoption, or migration ownership changes.
---

# Home Assistant MCP in Pi

[`.pi/mcp.json`](../../.pi/mcp.json) registers Home Assistant only for this
project. It preserves the existing NixOS MCP server and does not enable HA in
the shared host catalog. Pi must trust the project to load its configuration.
No host rebuild is needed for changes to this file.

## Authentication

The server uses OAuth, not an `op read` command or a stored bearer token in
Git. Pi keeps OAuth credentials in `~/.pi/agent/mcp-auth.json` and refreshes
access tokens. Do not copy that file or browser callback URLs into the repo,
logs, or issue reports. Revoked or expired refresh credentials require sign-in
again.

The explicit client ID is `http://127.0.0.1:8765/`; the callback is
`http://127.0.0.1:8765/callback`. Keep their scheme, host, and port aligned.
Home Assistant accepts URL client identifiers with same-origin redirects.
The callback listener runs on the machine running Pi, not the HA server.

Do not replace these settings with dynamic registration or forced
`clientRegistration: "cimd"` without retesting. During setup, dynamic
registration failed because HA did not support it. Forced CIMD also failed
Pi's public-client metadata check despite HA advertising document support.
The explicit client ID avoids both discovery paths.

## Sign in and verify

In Pi, run these commands separately:

```text
/reload
/mcp login homeassistant
```

Complete HA authorization in the browser while Pi's callback listener is
running. Alternatively, from this checkout:

```sh
pi mcp login homeassistant --local --timeout 300
```

If authorization times out, start a fresh sign-in rather than reuse the old
browser URL. If port 8765 is occupied, finish or stop the earlier sign-in
before retrying. For a browser on another machine, use Pi's interactive
redirect-URL prompt without sharing the URL in chat.

Verify with a fresh process:

```sh
pi mcp list --json | jq '.servers[] | select(.name == "homeassistant") | {name, scope, state, toolCount: (.tools | length), resources}'
```

Expect `scope: "project"` and `state: "connected"`. Other servers needing
authentication, such as Amp, can make the overall list command exit nonzero;
inspect the HA entry separately.

Verification on 2026-11-06 found HA connected with 43 tools and resources.
This proves authentication and discovery, not every tool's behavior or a
future token refresh. No device-control tool was invoked. HA exposes tools
that change devices and household state; connection does not authorize their
use.

## Casita evaluation candidate

[Casita](https://github.com/igrigorik/casita), announced in
[Ilya Grigorik's post](https://x.com/igrigorik/status/2127534829155803222),
is a candidate CLI and stdio MCP server for structured HA observation and
owner-allowed script execution. It is not installed or registered by this note.
The existing Pi OAuth connection above stays unchanged. The planned HA
configuration move to [Family Ops](https://github.com/edmundmiller/family-ops#home-assistant-agent-tooling-candidate)
does not depend on adopting Casita, which is an access tool, not an Alchemy
configuration provider. This note does not move the current Nix configuration
or authorize a host rebuild, restart, or live trial.

The read side adds JSON discovery, history/logbook queries, recorder statistics,
and read-only SQL over a local SQLite mirror. A read-only trial would start with
`casita doctor` to inspect scope, then compare `casita view :maintenance`,
`casita view :health`, and `casita view :stale` against known device conditions.
All three matter. `:stale` uses `last_reported`, not whether the value changed.
`casita view :muted` shows suppressed entities. Freshness comes from
`ha.state_stale` and state age; `--fresh` requests a pull but cannot prove HA
was reachable. These are upstream command examples, not installed repo tasks.

A future installation needs a pinned package and Node 22.16+ with `node:sqlite`.
Casita uses `CASITA_HA_TOKEN`, separate from Pi's OAuth credentials. Catalog and
live script-exposure checks require admin access. Upstream supports a separate
`CASITA_HA_ADMIN_TOKEN` for those checks and a non-admin token for other calls.
Neither token is scoped to Casita's policy. Secrets belong in the existing
secret-delivery mechanism, never Git, command arguments, or copied MCP JSON.

The adoption decision needs these limits from the upstream README and security
policy:

- Fresh configuration has no write allow prefixes. State reads require Assist
  exposure and must pass deny rules, but SQL can list unexposed entity IDs,
  names, and areas. Read exposure revocation can lag by two catalog TTLs.
- Only exposed, allow-prefixed scripts that pass deny rules can run. Denies
  match script IDs, not downstream actions. Single-purpose scripts and reviewed
  fields matter more than a safe-looking name. A preview sends nothing without
  `--execute`, but that flag is not a human confirmation gate.
- Same-user shell access can read the HA token and bypass Casita. MCP isolation
  only helps if the agent lacks both credentials and direct HA access. Device
  names and log messages are untrusted text, not instructions.
- `RUN_OUTCOME_UNKNOWN` means the script may have run. Check state and history
  before retrying. An empty `changed` list does not prove no effect.

Reviewed on 2026-12-01 against
[v1.0.1 source](https://github.com/igrigorik/casita/tree/d09069e228149e0936935a0834d5ac03307454b9).
Upstream reports limited real-house testing and no independent security review.
Recheck its [README](https://github.com/igrigorik/casita#readme) and
[SECURITY.md](https://github.com/igrigorik/casita/blob/main/SECURITY.md) before
installation. This documentation grants no new device-control permission.

## Migration handoff and rollback

The proposed [Home Assistant migration approach in Family Ops](https://github.com/edmundmiller/family-ops#home-assistant-migration-approach)
holds the shared staging and acceptance criteria. It draws on Josh Bleecher
Snyder's [Have an Agent Babysit Your Migrations](https://blog.exe.dev/autopilot-migrations),
published 2026-12-01 and read 2026-12-03. The post proposes planning the full
migration, monitoring signals, escalation rules and safe working windows before
an agent carries the rollout through its waiting periods. It supplies no HA
integration. Casita remains a separate observation-tool candidate.

For the source-side handoff:

- Record the exact dotfiles revision, affected configuration and stable entity
  and automation IDs, secret references, durable state and recovery evidence.
  Distinguish source relocation from live ownership transfer. Host OS, agenix
  and filesystem configuration stay in dotfiles/NixOS unless explicitly moved.
- Retain one configuration writer and one active device-action path per migrated
  slice. Do not enable old and new automations together for comparison. Shadow
  checks must not control devices. Keep recovery sources, but retire old active
  configuration only after the Family Ops acceptance gates pass.
- Preserve the [HA deployment safeguards](../runbooks/deploy-nuc.md#ha-preservation-and-configuration-reloads).
  Systemd reload sends SIGHUP and restarts HA. Reloadable automation, script and
  scene changes use HA's own domain reloads through the guarded deployment
  route. Those reloads can cancel running actions. Necessary restarts use the
  existing manual exact-revision restart path and its authority requirements.
- Before cutover, define how to stop the new action path and restore the old
  owner through its guarded route without concurrent writers. Preserve secrets
  and durable state. Reverting code does not undo device actions. After an
  uncertain outcome, inspect actual state and history before retrying or
  restoring ownership.

These are proposed handoff constraints, not a completed migration or a second
rollout runbook. This note changes no Nix configuration, deployment ownership,
Pi access or HA state. It installs no supervisor or schedule and grants no
deployment, reload, restart or device-control authority.

## References

- [Home Assistant authentication API](https://developers.home-assistant.io/docs/auth_api/)
- [Host-owned MCP catalog](../adr/0013-host-owned-agent-mcp.md)
- Installed Pi documentation, `docs/mcp.md`, for OAuth and project configuration.
