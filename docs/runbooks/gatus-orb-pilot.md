---
purpose: Prepare outbound Gatus health reads from opt-in Amp E2B Orbs.
applies_to: The dotfiles project only, with no host deployment or subnet routing.
entrypoint: Approve the separate tailnet identity and policy before enabling DOTFILES_ORB_GATUS.
verification: Read Gatus statuses and verify denied destinations using the pilot identity.
update_when: Pilot scope, workload identity, lifecycle hooks or approved destination changes.
---

# Gatus Orb pilot

The pilot reads `GET https://gatus.cinnamon-rooster.ts.net/api/v1/endpoints/statuses`.
It is disabled by default. Preparation does not authorize publication, tailnet
changes, Amp settings changes, device enrollment or deployment.

## Access must be separate from other agents

Use a new `tag:amp-orb-gatus`. Do not reuse `tag:amp-agents-workspace`,
`tag:server` or `tag:github-nuc-deploy`. The tailnet repository currently gives
the first two broad access, and the deployment tag has privileged NUC SSH access.

After Edmund approves the access change, use `infra/tailnet` in
`edmundmiller/family-ops` (Amp project `the-millers/family-ops`) to add the tag
owner and this grant through its Alchemy `TailnetAccess/prod` workflow:

```json
{ "src": ["tag:amp-orb-gatus"], "dst": ["svc:gatus"], "ip": ["tcp:443"] }
```

This is a service VIP grant, not a grant to `tag:nuc` or `tag:server`.
Preserve the service's existing addresses and configuration. Add policy tests
that accept `svc:gatus:443` and deny NUC SSH, Gatus's backend port 8084,
other service VIPs and other Gatus ports. Check all grants and legacy ACLs for
wildcard rules that also match the new tag. Grants add access; a narrow new
grant cannot restrict an existing broad grant. No SSH rule, subnet route,
exit node, incoming Orb service or host change belongs in this pilot.

TCP policy cannot enforce HTTP methods or paths. The helper sends only the
fixed GET above, without credentials or redirects. This is a read-only agent
workflow, not a server-enforced GET-only credential. If hard HTTP-level isolation
is required, stop before enrollment and approve a separate read-only proxy.

## Prefer OIDC over a stored auth key

Create a separate Tailscale federated trust through the tailnet owner, using:

- Issuer `https://ampcode.com/api/workload-identity`.
- Subject `user:user_01KD5W4KGKZYDAZ5P9FKNAM2D1:project:978e5aee-3a06-48c1-bdf7-00132b5db44a`.
- Custom claims `project_id=978e5aee-3a06-48c1-bdf7-00132b5db44a`,
  `workspace_id=f6009c60-fceb-41b0-b1b3-472745af2749` and `token_use=exchanged`.
- Scope `auth_keys`, with only `tag:amp-orb-gatus` allowed.

These IDs were read from this Orb and the live, personally owned dotfiles Amp
project. Recheck them if project ownership changes. Match the provider's exact
audience; an audience alone does not restrict identity. Resume requests a
preauthorized ephemeral key through this project trust. Otherwise each fresh
Orb would need device approval. Tailnet-wide device approval stays enabled.

After separate approval, set **project**, not workspace, environment variables
`TAILSCALE_CLIENT_ID`, `TAILSCALE_AUDIENCE` and `DOTFILES_ORB_GATUS=1`.
The client ID and audience are identifiers, not secrets. No tagged auth key or
long-lived secret is needed. Never paste a token or auth key into chat. An auth
key fallback would need its own approval and secure Amp secret entry; this
implementation deliberately does not accept one.

## Hooks install before snapshots and authenticate after activation

The existing setup/resume work stays intact. With the flag unset, neither hook
invokes the pilot. When enabled:

- Setup installs from the signed repository for Debian 12 or 13, blocks package
  service startup, and leaves `tailscaled` disabled. It never authenticates.
  It refuses an existing Tailscale state file rather than snapshotting identity
  or deleting an existing enrollment.
- Resume applies Amp's E2B network-up override, starts the daemon and exchanges a
  project-scoped OIDC token from a mode-600 temporary file. It removes the file
  after success or failure. Enrollment is ephemeral, uses a thread-derived
  hostname, disables SSH and incoming connections, and accepts no subnet routes
  or exit node. Normal MagicDNS is enabled for the service hostname.

Container-based self-hosted Orbs are rejected. Their device and networking
requirements need separate validation. This pilot does not change their hosts.

Land the hooks only after approval. Enabling project settings and starting a
fresh Orb are separate approved steps. Existing Orbs do not gain the package
just because a repository file changed. For an explicitly approved trial in
this checkout, run the pilot's `setup` and `resume` phases directly with the
approved environment rather than rerunning unrelated setup work.

## Acceptance needs a real pilot enrollment

After the access change and device enrollment are approved, run
`DOTFILES_ORB_GATUS=1 bash .agents/gatus-pilot read`. Inspect the returned JSON
for current endpoint results, not merely a successful TLS connection. Repeat
after Orb pause/resume and confirm the node keeps only the pilot tag. If a new
node needs manual approval, check the client ID options and federation scope.

Verify the policy's denied destinations with the same identity. Any live
negative probes must be separately scoped and approved; do not attempt a
deployment or SSH login as an access test. Record failed DNS, transport, HTTP
and JSON checks separately. Fixture tests do not prove tailnet connectivity.

To stop an approved trial, log out the pilot node and stop/disable its daemon,
then unset the project opt-in. Unsetting the flag alone does not disconnect an
already running node. Removing the tag's grant and federated trust is a separate
tailnet change. Never delete a state file or revoke another agent's identity.

Reference: [Amp's Tailscale guide](https://ampcode.com/docs/orbs/customizing#use-tailscale).
