# Seqeratop

Work nix-darwin host, user/`primaryUser` `edmundmiller`. Hardware hostname
`L19W56QXR4` aliases `darwinConfigurations.Seqeratop`. Package/module selection
is in `default.nix`; Homebrew inventory is in `homebrew.nix`.

- Homebrew supports ARM + Rosetta, auto-migration, and mutable taps.
- QMD is Nix-managed; activation removes stale bun/npm shims.
- Credentials use 1Password/work SSO. This host has no Tailscale access to NUC.
- `hey re` requires interactive sudo; provide an attached terminal for the user
  rather than assuming passwordless activation. Rollback: `hey rollback`.

### Agent observability

`agento11y.nix` installs Grafana agento11y and the Pi package, registers the
native Codex and Claude Code plugins, and merges Cursor's hooks during `hey re`.
Versions are pinned in that file and `packages/agento11y/default.nix`. Other
hosts are unaffected. Codex requires a one-time `/hooks` review to trust the five
plugin hooks after installation; restart existing agent sessions after rebuilding.

Claude Code is wired through `agento11y claude install --json` rather than a
`claude plugin marketplace add --ref`, because Claude's marketplace command has
no ref pin. The pinned agento11y binary is what the plugin's hooks invoke.
`agento11y claude install` checks `installed_plugins.json` and returns
`already_installed` without writing `enabledPlugins`. This activation then runs
`claude plugin enable agento11y-claude-code@agento11y`.
`claude-settings-bootstrap` keeps that enabled entry when it is already present.
Keep this activation ordered after the bootstrap so enable is the last writer.

`config/agento11y/config.env.tpl` is the source for the private mode-0600
`~/.config/agento11y/config.env`. Activation resolves its 1Password references
with `op inject`; unlock 1Password before rebuilding. The item's `username`
field holds the ingest URL and `credential` holds the token. The tenant and
OTLP endpoint come from its setup notes; update the template if the stack moves.
Capture is metadata-only, with guards and local full-content storage disabled.
The template sets `AGENTO11Y_USER_ID=edmundmiller` for default user attribution and
retains `AGENTO11Y_TAGS=user=edmund` in the shared stack.

Verify configuration and all three export routes with `agento11y doctor --json`.
Then complete one turn in each client and check Grafana Agent Observability;
the doctor's empty requests prove connectivity, not delivery of client turns.
For removal, run `agento11y cursor uninstall`,
`codex plugin remove agento11y-codex@agento11y`, and
`claude plugin uninstall agento11y-claude-code@agento11y`, remove the host
import, and rebuild. The private config can be deleted when no integration uses it.

Before applying the requested change, run `hey check hosts/seqeratop` and
`hey check --platform darwin`. Treat the doctor and client-turn checks as
post-activation evidence, not substitutes for source evaluation.
