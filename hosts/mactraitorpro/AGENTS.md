# MacTraitor-Pro

- The standalone Tailscale GUI app owns the tunnel; Rex owns remote terminals.
  Nix tailscaled and the Homebrew formula must stay disabled. App login is a
  one-time state change; see [Tailscale](../../docs/tailscale.md).
- Host credentials use 1Password. A new terminal picks up `$DOTFILES_BIN`
  if `hey` is missing after activation.

Workload routing: [workload-placement.md](workload-placement.md).
Use `hey check hosts/mactraitorpro` for portable routing and
`hey check --platform darwin` for host evaluation.
