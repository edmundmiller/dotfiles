# NUC

NixOS home server, user `emiller`, timezone America/Chicago. Access via `ssh nuc`.
`default.nix` owns service selection; [deployment runbook](../../docs/runbooks/deploy-nuc.md)
owns deployment/recovery. Do not evaluate `nixosConfigurations.nuc` on Darwin;
the agent-skills platform mismatch requires Linux/NUC evaluation.

## Deployment provenance

`hey nuc-wt build` builds an isolated snapshot on NUC; `vm` builds its VM.
`validate` runs the full, NixOS/KVM and flake gates in an isolated user service.
These three actions accept uncommitted snapshots and do not activate a host.
`hey nuc-wt` defaults to dry-activate. All activation modes require a clean
commit. Use `NUC_WORKTREE_REMOTE_DIR` for checks on that exact snapshot; validation
also prints its report directory and unit. Active leases protect snapshots;
pruning retains five completed snapshots. See the runbook for service ownership.

`hey nuc` is the deployment interface. Manual GitHub deployments use
`hey nuc revision <SHA>` after authorized dispatch and successful exact-head CI,
with no second environment approval. The host wrapper
rechecks live main under its deployment lock; scheduled auto-upgrades are
disabled. Its opnix token stays root-only. See the deployment runbook for
bootstrap and rollback. There is no persistent `~/dotfiles-deploy` clone.

Use `hey check hosts/nuc` for portable routing, `hey check --platform nixos` for
full Linux evaluation, and `hey nuc-wt build` for an isolated snapshot build.
Only the last of those contacts the NUC; none deploys or activates it.

## Note 4C development approval

- Edmund's [standing approval](https://ampcode.com/threads/T-4e877316-5cb5-44cc-ba14-e63fca9cd190) covers routine Note 4C development, NUC orb maintenance and the non-production PTT/household-agent connection: implementation, tests, fixes, publication and guarded HA-preserving NUC deployments. Development breakage is acceptable; diagnose and repair it without asking for approval for each iteration.
- Deploy current green main, including intervening main changes such as Sonarr and tooling updates, without repeating the approval question. Bind each deployment to an exact SHA and its CI, retain the HA-preservation guard, serialize activation and verify live readback. If main advances before activation, refresh the target and CI rather than asking again solely because the revision changed.
- Routine board tests and test-build flashes retain the existing backup, identity, exclusive-serial-access and app-only-write safeguards. A historical custodian thread is not an approval requirement; coordinate active access through the device lock.
- HA restarts require Edmund Miller's explicit approval naming the exact target revision and restart, with an approval-message permalink. General shipping or host-change permission is insufficient. Use the manual exact-revision path in the deployment runbook and leave unrelated pending drift alone. Deleting retained containers/snapshots/rollback assets, enabling speech providers or camera capture, sending private audio to cloud services, and production gateway enablement remain separate decisions.

## Runtime ownership

- Hermes uses `pkgs.llm-agents."hermes-agent"` plus `overlays/hermes-agent/`,
  including the declarative Honcho SDK. Mutable pip repairs are not package fixes.
  Inspect `hermes-agent.service` and profile `hermes-gateway-*` units; timer
  executors and `$HERMES_HOME/cron/executor.json` stay synchronized.
- QMD uses llm-agents packaging. The host wrapper sets `NODE_LLAMA_CPP_GPU=off`;
  state stays under `~/.cache/qmd`, `~/.cache/node-llama-cpp`, and `~/.config/qmd`.
- Relaxed Nix sandbox permits network-dependent `__noChroot` builds. Generic
  Linux binaries use `programs.nix-ld`; missing libraries are diagnosed with `ldd`.
- Podman provides the Docker-compatible CLI/API. The manuscript Amp runner unit
  targets `~/src/fg/nascent-manuscript-main`; the official installer owns `~/.amp`.
- `~/.local/bin/tnote` targets `~/src/personal/tnote`, with no legacy fallback.
- Scintillate's declared vault `/home/hermes/repos/obsidian-vault` may resolve
  inside its compatibility container to `/home/emiller/obsidian-vault`; `.git`
  must exist at the resolved mount.

## Data and recovery constraints

- General and audiobook backups use separate R2/restic repositories. BorgBase
  is quota-limited to 10 GB; keep large media out. Preserve one `/audiobooks`
  backup unless retention/restore requirements justify splitting it.
- R2 uses restic's S3 backend directly. Agenix environment files carry
  `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `RESTIC_PASSWORD`, and
  `RESTIC_REPOSITORY`; no rclone is needed. ZFS/znapzend remains disabled.
- HA `.storage` persists across rebuilds; do not edit it directly. Declarative
  automation startup policy is defined in the HA domain guide. NUT owns USB UPS
  and shutdown; HA is a loopback read client. [UPS.md](UPS.md) covers recovery;
  routine checks must not invoke power-cut commands.
- Mill Docs pull conflicts are reported as Healthchecks failures even when the
  service exits successfully. Preserve its index/stash; do not reset, clean,
  abort, or drop data to make the timer green. Resolve the conflict, then verify
  the next authorized service run from its journal.
- Linear OAuth bootstrap seeds `~/.local/state/hermes-linear/token` only when
  absent. `bin/linear-oauth-refresh` recovers access/refresh tokens from a Mac;
  `--no-deploy` still reauthorizes, encrypts, and seeds state. The full command
  also deploys. It needs browser consent and SSH, with callback on port 9999.
- Gatus monitoring and dead-man's-switch details belong in
  [its module guide](../../modules/services/gatus/AGENTS.md).
