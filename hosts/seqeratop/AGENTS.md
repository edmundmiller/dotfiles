# Seqeratop

Work nix-darwin host. Credentials use 1Password/work SSO. This host has no
Tailscale access to NUC.

- `hey re` requires interactive sudo; provide an attached terminal for the user
  rather than assuming passwordless activation. Rollback: `hey rollback`.
- Before applying a change, run `hey check hosts/seqeratop` and
  `hey check --platform darwin`.

### Agent observability

Activation resolves `config/agento11y/config.env.tpl` with `op inject`; unlock
1Password before rebuilding. Keep capture metadata-only, with guards and local
full-content storage disabled. Update the template if the Grafana stack moves.

Claude Code is wired through `agento11y claude install --json` rather than
`claude plugin marketplace add --ref`, because the marketplace command has no
ref pin. Keep the `agento11y` activation ordered after
`claude-settings-bootstrap` so `claude plugin enable` is the last writer.

Codex requires a one-time `/hooks` review to trust the plugin hooks after
installation; restart existing agent sessions after rebuilding.

After activation, run `agento11y doctor --json`, then complete one turn in each
client and check Grafana Agent Observability; the doctor's empty requests prove
connectivity, not delivery of client turns. These are post-activation evidence,
not substitutes for source checks.

For removal, run `agento11y cursor uninstall`,
`codex plugin remove agento11y-codex@agento11y`, and
`claude plugin uninstall agento11y-claude-code@agento11y`, remove the host
import, and rebuild. Delete the private config when no integration uses it.
