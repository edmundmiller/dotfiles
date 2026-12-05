---
purpose: Route NUC deployment and recovery to the supported hey commands.
applies_to: Building, activating, or rolling back the NUC configuration.
entrypoint: Read docs/runbooks/deploy-nuc.md and packages/hey/nuc-tasks.bend.
verification: Run hey nuc-wt build and inspect services after authorized activation.
update_when: NUC deployment transport, source isolation, or recovery changes.
---

# NUC deployment

The canonical procedure is [the NUC deployment runbook](../../docs/runbooks/deploy-nuc.md).
`bin/hey.d/nuc/` contains mise entrypoints. Native controllers and guards live in
`packages/hey/nuc-*.bend` and `packages/hey/snapshot-*.bend`.

`hey nuc` runs `nixos-rebuild` locally when invoked on the NUC. From another
host it syncs the worktree to a unique `/tmp/dotfiles-worktree-*` directory,
then evaluates and builds on the NUC. Each invocation owns its snapshot;
active leases protect it, and pruning retains five recent snapshots.

```bash
hey nuc-wt build          # build without activation
hey nuc-wt                # dry-activate from the synced snapshot
hey nuc-wt test           # activate until reboot
hey nuc-wt switch         # activate and select the boot generation
hey nuc                  # deploy, choosing local or remote by hostname
```

Activation modes require a clean commit; dirty snapshots support build, VM and
validation checks. A request to apply a NUC change includes `test` or `switch`
and necessary service restarts without another approval. Exclude unrelated pending drift.
Do not evaluate `nixosConfigurations.nuc` on macOS; use the remote build.

## Recovery and verification

This `nixos-rebuild` path does **not** provide deploy-rs magic rollback.
Keep console access available for networking changes. The separately exposed
`hey deploy HOST` command uses deploy-rs; it is not the implementation of `hey nuc`.

```bash
hey nuc-status
hey nuc-service home-assistant
hey nuc-logs home-assistant 100
hey nuc-generations
hey nuc-rollback          # restore the prior generation for the requested recovery
```

Private GitHub inputs use `nix-private-github` and the root-owned token file.
Never print the token. Automatic NUC upgrades are disabled. Follow the runbook
for exact-revision deployment and its CI requirements. The original host-change
request supplies deployment authority.
