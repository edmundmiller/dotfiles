# Hosts

Place services by role, even when another NUC hosts them during a move:

- `nuc-home` runs house controls, household records, UPS monitoring and dashboards. Keep builds off it.
- `nuc-compute` runs builds, agents, orbs and file sync.
- `nuc-lab` runs media and downloads, fitness services and Latitude. Keep their production data on `/srv/workloads`.

There are two Darwin hosts: MacTraitor-Pro and Seqeratop. Seqeratop's macOS
hostname is `L19W56QXR4`; `darwinConfigurations."L19W56QXR4"` is an alias so
`hey re` resolves it, not a third Mac. Call it Seqeratop to the user.

Usernames are deliberately different per host (`emiller` on `mactraitorpro`
and `nuc`, `edmundmiller` on `seqeratop`). Do not unify them; that breaks home
paths, permissions, and secret wiring.

For new host setup or redeployment, read [the provisioning guidance](../docs/install.md#nixos-host-setup-and-redeployment)
before disk work.

Secrets: a changed encrypted file is not in decrypted runtime state until the
target rebuilds. Recipient changes also require re-keying.

Run `hey check hosts/<host>` before activation, plus the matching
`hey check --platform <suite>` when the change depends on host evaluation;
neither activates the host. Before Mac activation, require
`hey check --platform darwin` or explicitly requested native CI for the exact
candidate. Default CI does not certify Darwin.
