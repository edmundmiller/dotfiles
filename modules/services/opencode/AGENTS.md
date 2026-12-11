# OpenCode service

The NUC Podman container here is separate from the workstation OpenCode CLI
module; change the one the task owns.

Tailscale Service VIP definitions and ACL grants belong in the tailnet repo,
not manual admin-console approval, even where `default.nix` comments describe
console steps.

A deploy timeout does not mean activation failed. Before retrying any state
change, inspect the target units (`podman-opencode.service`,
`opencode-tailscale-serve.service`, their journals, and the service proxies
in `tailscale status --json`).

After deployment, verify the container unit, the Serve unit, and the private
HTTPS endpoint separately.
