# Dotfiles

- Apply requested host changes on the target, including necessary rebuilds or restarts. Leave unrelated drift alone. Source-only work stops at validation.
- Push, publish, rotate secrets or delete data only on request.
- Validate changes with `hey check path...` (`hey check --help`) or the focused tests under `tests/`.
- Keep secrets out of Git, logs, command arguments and Nix output.
- For home LAN routes, router access, waking Meshify, Steam Deck streaming or ASUS DSC, start with [Home network](docs/runbooks/home-network.md). Ask before changing the gateway.
- For Tailscale Services, give clients the service URL (`https://<service>.cinnamon-rooster.ts.net`). Keep it stable across host moves. If access fails, check Tailscale and the app’s saved server before suggesting a different address. Treat host URLs and public Funnels as fallbacks, not replacement app servers.
- In every Dr Eggbot Space thread, load [launching-amp-spaces](.agents/skills/launching-amp-spaces/SKILL.md) before replying.
