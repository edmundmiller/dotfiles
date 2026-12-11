# NUC services

Wrap upstream NixOS modules under `modules.services.<name>` and enable them in
`hosts/nuc/default.nix`. Credentials use agenix paths, with ownership matching
the consuming service user.

## Registry ownership

Each service declares its own `lib.my.mkRegistry` defaults; add Gatus
endpoints and Homepage cards in the owner, not in the aggregators. Only
resources without a module stay hard-coded there. Homepage groups must already
exist or cards are silently dropped. Widget secrets use `{{HOMEPAGE_VAR_*}}`
backed by `homepage-env.age`.

## Validation and deployment

Tests cover wrapper options, guards, registries, generated config and local
integration, not daemon behavior nixpkgs already tests. Prefer the service's
native parser for generated config; reserve `_tests/` VM checks for runtime
contracts and targeted Linux/NUC runs.

Run `hey check modules/services/<name>` first. Add
`hey check --platform services-vm` only when that VM suite covers the changed
runtime contract; use `--platform nixos` for full NUC evaluation. Build with
`hey nuc-wt build`; apply with `hey nuc`. A local build or Mac activation does
not update the NUC; completion includes checking the changed service on the NUC.

## Tailscale services

Keep backends loopback-only where supported, or restrict their port to
`tailscale0`. The dotfiles module owns the `tailscale serve` proxy.

VIP service definitions and ACL grants belong to `~/src/personal/tailnet`, not
manual admin-console approval. Tailnet changes require separate authorization.
When updating a VIP service through the API, preserve its two existing `addrs`.
Successful device registration reports `approvalLevel: approved:auto` and
`configured: ready`.
