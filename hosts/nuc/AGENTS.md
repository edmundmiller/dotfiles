# NUC

[Deployment runbook](../../docs/runbooks/deploy-nuc.md) owns deployment,
bootstrap, rollback and recovery. Do not evaluate `nixosConfigurations.nuc` on
Darwin; the agent-skills platform mismatch needs Linux or NUC evaluation.

## Checks and activation

`hey check hosts/nuc` covers portable routing, `hey check --platform nixos` full
Linux evaluation, and `hey nuc-wt build`/`vm`/`validate` isolated snapshots on
the NUC. None of them activates. Every activation mode needs a clean commit.

## Note 4C development approval

- Edmund's [standing approval](https://ampcode.com/threads/T-4e877316-5cb5-44cc-ba14-e63fca9cd190) covers routine Note 4C development, NUC orb maintenance and the non-production PTT/household-agent connection: implementation, tests, fixes, publication and guarded HA-preserving NUC deployments. Development breakage is acceptable; diagnose and repair it without asking per iteration.
- Deploy current green main, including intervening main changes, without repeating the approval question. Bind each deployment to an exact SHA and its CI. If main advances before activation, refresh the target and CI rather than asking again.
- Board tests and test-build flashes keep the backup, identity, exclusive-serial-access and app-only-write safeguards. Coordinate active access through the device lock, not a historical custodian thread.
- Separate decisions: deleting retained containers, snapshots or rollback assets; enabling speech providers or camera capture; sending private audio to cloud services; production gateway enablement.

## Data and recovery constraints

- BorgBase is quota-limited to 10 GB; keep large media out. Preserve one
  `/audiobooks` backup unless retention/restore requirements justify splitting it.
- HA `.storage` persists across rebuilds; do not edit it directly.
- NUT owns the USB UPS and shutdown; HA only reads it. [UPS.md](UPS.md) covers
  recovery; routine checks must not invoke power-cut commands.
- Mill Docs pull conflicts surface as Healthchecks failures even when the
  service exits successfully. Preserve its index/stash; do not reset, clean,
  abort, or drop data to make the timer green. Resolve the conflict, then verify
  the next authorized run from its journal.
- Gatus details: [module guide](../../modules/services/gatus/AGENTS.md).
