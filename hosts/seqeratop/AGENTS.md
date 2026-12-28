# Seqeratop

The machine reports hostname `L19W56QXR4`; that is this host. Call it
Seqeratop to the user and count it once when listing Darwin hosts.

Work Mac: 1Password/work SSO, no Tailscale access to NUC. `hey re` needs
interactive sudo, so give the user an attached terminal. Unlock 1Password
before rebuilding (agento11y config uses `op inject`).

## agento11y

- Keep capture metadata-only with guards and local full-content storage off.
- Keep its activation after `claude-settings-bootstrap` so `claude plugin
enable` writes last; the marketplace command can't pin a ref.
- After rebuilds, Codex needs a one-time `/hooks` review; restart sessions.
- `agento11y doctor --json` proves connectivity, not delivery: complete one
  turn per client and check Grafana.
- Removal: uninstall the cursor, codex and claude plugins, drop the host
  import, rebuild, then delete unused private config.
