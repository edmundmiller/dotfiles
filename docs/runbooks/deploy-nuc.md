---
purpose: Deploy and verify the NUC from the dotfiles worktree.
applies_to: NUC builds, switches, rollbacks, and deployment recovery.
entrypoint: Run `hey nuc dry-activate`, then `hey nuc`.
verification: Confirm the generation and relevant systemd services on the NUC.
update_when: NUC authentication, build location, commands, or verification changes.
---

# Runbook: Deploy to NUC

## Requested host work

A request to change or repair the NUC includes the deployment and service
restarts needed to apply it. Use that request as the authority reference required
by guarded commands; do not ask for a second approval. Preserve unrelated pending
drift, retained data, and the exact-revision, CI, lock, and health checks below.
Handle safety preconditions before writes. Stop only for a password or credential
you cannot satisfy, and state exactly what is needed in one line. Publication and
changes outside the requested host work retain their separate boundaries.

## Hermes retirement

Hermes is disabled in the checked-in NUC configuration through
`modules.services.hermes.enable = false`. Gateways, the dashboard, Tailscale
Serve unit, manual cron/DJ executors, and host activation writers follow that
switch. The existing cron timers remain disabled. Home Assistant's Good
Morning scene and guarded ten-minute desk timer remain, without invoking Betty.
The older enabled-dashboard and runtime checks use an explicitly enabled test
fixture, not the production configuration.

Retirement does not delete profile homes, the shared Hermes home, container
storage, OAuth state, encrypted secrets, or 1Password records. The existing
hourly `hermes-profile-state` backup retains all six original `.hermes` paths
and retention settings independently of service enablement. It does not add
coverage for the shared home or sibling `.codex` directories.

Local source changes do not stop a running deployment. Apply a requested
retirement, then verify `nuc-hermes-retired` and
`nuc-hermes-profile-backups`, confirm all Hermes and associated Buzz units and
timers are inactive, and confirm the Hermes Tailscale Serve mapping is gone.
Do not clear unrelated Tailscale mappings or remove stored data. Check that HA,
Music Assistant, and Amp remain healthy. Existing credentials are retained,
not revoked. Removing credentials, state, or the tailnet service registration
requires a separate decision.

Removing the DJ `shell_command` changes HA's core configuration, not only its
reloadable scripts. A requested retirement includes this necessary HA restart.
Use the manual exact-revision restart path below, retaining the original request
as its authority reference.

The Hermes sections below describe the former deployment and recovery history,
not the current service selection. Do not run their restart or cutover steps
as part of retirement. The Mac's separate local Hermes installation is unchanged.

## Hermes 2026.9.14: Cadu-focused configuration

The current candidate uses Hermes 0.21.3 (2026.9.14), retaining only the Nix
Python interpreter/thread-pool compatibility patches. The custom behavior
patches remain in agents-workspace but are excluded from the build. Buzz and
Slack platform plugins, native ingress, ACP fallback, and Buzz presence are
disabled by `hosts/nuc/hermes-cadu.nix`; their credentials and state are retained.
The same host module allowlists `cadu-mail` and asserts Hermes >=0.21.3 before
the system can evaluate. Its `himalaya` runtime dependency is available in
every gateway container. Other integrations, including Betty's Photon
configuration, are unchanged.

The six profile gateways remain enabled for upstream scheduling and their
remaining configured platforms. The Amos, Betty, and Scintillate systemd
cron-tick timers are disabled because the custom `cron.gateway_ticker` guard
is no longer applied. The gateway's native scheduler now owns those profiles.
Old `cron/executor.json` files are not current scheduler-health evidence.
Existing jobs addressed to Buzz/Slack are not migrated to a different recipient;
their delivery needs a separately chosen destination.

Use `nuc-hermes-dashboard-enabled`, `nuc-hermes-native-vault-package`, and
`nuc-hermes-cron-executors` on the synced NUC worktree to verify the configuration.
After deployment, check in-container `hermes --version`, authenticated Cadu
toolsets for every profile, native `vault.*` RPC availability, absent Buzz/Slack
connections and presence, and native cron status. Service active state alone
does not prove package adoption. Do not initialize or migrate a real vault to
test availability. External 1Password/Bitwarden sources remain disabled until
explicitly authorized; Cadu pairing and grants are unchanged.

Gateway unit changes use `ExecReload` with SIGUSR1, which asks Hermes to stop
accepting new turns and drain active work before its supervisor launches the
new process. Before any separate manual restart, query
`/api/status?profile=<profile>` on the authenticated dashboard and require
`gateway_busy=false` and `active_agents=0`. Prefer
`systemctl reload hermes-gateway-<profile>` or
`hermes --profile <profile> gateway restart --system`; raw `systemctl restart`
uses SIGTERM and may interrupt a turn. Afterward, confirm the PID changed and
run `hermes --version` inside that process's container. The dashboard process
has separate sessions; check `session.active_list` before restarting it.

The older cron-ownership and Buzz-rollout sections below are recovery history
for the parked patch stack, not instructions for this configuration. Do not
run their cutover or timer-health procedures on the Cadu-focused deployment.

## Note4C wired-headset inspection

The separately authorized `headset-diagnostics` operation in **Deploy NUC**
reads the NUC combo jack's controller, ALC256 identity, PCM stream status and
allowlisted headset/source/level controls. It runs the exact published
`config/amp-orbs/headset-bench.py` after the workflow's normal exact-main CI
guards, using ALSA tools and Python from the public locked Nixpkgs revision.
It opens the sound control interface for reads only. It does not open a PCM,
record, play, change a mixer setting, activate NixOS or migrate an orb.
Its default workflow title is not evidence of a host deployment. A jack flag
or selected source is metadata, not proof of a working acoustic signal.
The same read-only report includes the last ten aggregate trial receipts,
pending restoration status, bench units' state and their last twenty
journal messages within thirty minutes. It never starts recovery or a trial.

The `headset-probe-quiet` and `headset-probe-tone` operations each start one
six-second capture through the deployed `note4c-headset-probe@` unit. They
temporarily select and enable Headset Mic without writing capture gain, headset
boost or master volume. Quiet disables output. Tone enables only the existing
output switch and plays the same finite left-only 1/2 kHz fixture, at its fixed
digital peak 4096 and the unchanged current master level, never above raw 60.
Neither operation opens the Note4C or requires its owner orb awake.

During capture, the probe verifies live ADC 0x08 and mixer 0x23 with only headset
pin 0x19 unmuted, pin input/VREF80, physical gain readback and stereo 48 kHz format.
It returns sample count, peak, RMS, DC mean, AC RMS and peak-to-peak variation
overall and in quarter-second windows. Raw PCM stays in unswappable service RAM
and is discarded. Tone detection is retained separately and cannot exclude
electrical crosstalk. Both modes share the existing durable budget, lock and
crash-recovery snapshot, and verify all inspected controls restored and PCM
closed. Dispatch only after HA-preserving deployment and exact-head CI; each
operation checks deployed revision/source and HA PID/start-time continuity.

The `headset-calibration` operation starts the Nix-owned `note4c-headset-calibration.service` once, only after exact deployed-revision, source-hash and loaded-unit checks. Deploy the source first through the ordinary guarded NUC path. The unit has no timer, boot dependency or listener. It grants the orb no sound-device access and requires no orb migration. Edmund has given standing approval for this scoped local bench's reversible tests, routing, publication and deployment. Do not request approval for each run. Preserve the limits below and ask only for an irreversible risk or a different scope such as purchases, cameras, cloud speech or the voice gateway.

Calibration requires the pinned Intel controller, ALC256, connected headphone jack, known gain/source contract and closed analog streams. It snapshots six controls, selects only `Headset Mic`, disables boost, sets capture to 0 dB, and limits master playback to raw 60/87 at -20.25 dB. It captures six seconds at 48 kHz/S16_LE/stereo and plays one second each of 1 kHz and 2 kHz at digital peak 4096. No Note4C serial action or recording is included. Reference playback waits for one second of captured samples. A separate eight-second watchdog kills the recorder if necessary. These are software limits, not an independent hard-real-time hardware cutoff.

The root-only durable ledger reserves a trial before mixer writes and permits at most ten starts in any rolling 30 minutes, including failed or interrupted reservations. A lock excludes overlapping service/recovery operations. Capture stays in RAM; the program writes no raw audio or transcripts. The service disables core dumps and swap for its cgroup and returns only aggregate channel levels, clipping and tone-rise measurements. Both tones must exceed their background by more than 6 dB in the same unclipped channel. A successful workflow means measurement and cleanup completed, not that a signal was detected, speech was intelligible, or the Note4C path worked. Check those separate JSON fields. Only records after the pre-start journal cursor are returned.

Normal and failed runs close child processes and restore saved controls. `ExecStopPost` also attempts restoration after abnormal process exit. Restoration refuses open streams or an unrecognized external control change, retains its recovery snapshot and blocks new trials. It never overwrites a different setting to manufacture a clean result. Route polling stops and discards a trial on observed drift; it cannot make the host mixer exclusive against an unrelated privileged writer. Calibration and the independent-path operation below share this lock and ledger. Never run an independent second budget or automatically repeat an uncertain device command.

### Independent Note4C audio paths

The explicitly dispatched `note4c-independent-paths` operation runs two directions separately. It reserves both trials atomically before any reset, mixer write or stimulus. Reservations count even if preparation fails. Each admission expires within four minutes. Budget entries remain counted for 30 minutes after the latest possible start, with a conservative five-minute allowance for preparation and interrupted jobs. An uncertain command is never resent.

This operation keeps the workflow's exact-main CI and `expected_sha` checks, but separately requires `note4c_host_sha` to pin the approved active dotfiles revision and `note4c_fixture_sha256` to pin the three-second reference PCM. Before starting either bench process, it checks that live revision, both deployed source hashes against the captured workflow checkout, the loaded unit state, and the fixture hash generated from the deployed bench in RAM. It rechecks the live revision after interpreter preparation. An unrelated publication-only main commit therefore needs no host activation to run the existing bench. Missing or mismatched pins fail before any trial starts; other operations retain their existing revision contracts.

With `note4c_probe_only=true`, those same checks report verified host/source/fixture pins and exit before starting either process. This mode opens no PCM or board device, changes no mixer controls, reserves no trials and does not require the device-owner orb awake. It does not verify firmware or boot health; those remain part of the later real batch admission. The default is `false`, so a real batch still requires its separately coordinated owner-awake window.

The sandboxed host bench opens a root-only Unix socket for this invocation, not at boot. The fixed host coordinator uses rootless Podman to execute its exact source as UID1000 inside the already-running, pinned device-owner orb. It does not wake or migrate an orb, grant new devices, or transfer serial custody. A read-only owner probe checks the private identity guard and interpreter before reservation. The private source guard is SHA-pinned and narrowed in memory to avoid reading unrelated USB serial attributes. Its accepted identity, exclusion, mount and competing-open checks remain. No private guard source enters this repository.

Podman inspection and the owner probe receive closed stdin. The workflow also closes coordinator stdin so an interactive child cannot consume the remote shell's remaining cleanup and exit checks. Actor failures return structured errors rather than a silent pipe closure. A green Actions result without matched measurement receipts and successful restoration is not a completed bench run.

The actor holds one named lock across read-only ROM provenance and the serial session. It verifies the live partition table, CRC-valid active OTA selection and exact application bytes, then requires a fresh healthy boot, mounted filesystem, completed native panel update, muted audio startup and USB maintenance. This procedure resets the application but never flashes it. Its application/source pins intentionally reject a later firmware revision until updated against new owner evidence. The UV-cache interpreter and private guard are existing owner-orb dependencies, not durable Nix deployments. A missing dependency fails closed. Other device controllers must remain stopped for this shared batch; the named lock cannot exclude a legacy controller that ignores it.

First, eight seconds of host microphone samples surround one unchanged SELFTEST. Reference-speaker playback is absent. The actor sends its one command only after one second of real captured samples. Both 1kHz and 2kHz must exceed the background by more than6dB in one unclipped channel. Board samples must be complete and unclipped, and the ordinary SELFTEST must pass before continuing.

Second, with external capture disabled, the headset plays three seconds of capped1kHz reference at the same master level. The actor sends a second SELFTEST only after the playback PCM reports RUNNING. The score uses only stage0, when the board amplifier is off, against the first trial's stage0. It requires over10dB rise, adequate absolute power, frequency dominance and tone power above35% of window RMS power. Reference playback must cover the entire observed board run, a conservative guard that does not assume nominal stage lengths equal wall-clock lengths. Uncovered timing is inconclusive, not a pass. The injected reference can deliberately make the second overall SELFTEST fail its quiet-control checks. Keep that verdict separate from this direction's score.

Both commands require the matched five-stage aggregate set, volume70 readback and explicit muted terminal. A post-command reboot, partial write, missing start or terminal, clipping, route drift or restoration conflict stops the batch. Independent nine-second child watchdogs and the service cgroup limit bound host execution. Raw capture exists only in RAM and is never persisted or exported, including on failure. Only aggregate measurements enter the root-only ledger and workflow journal. No speech recognizer, provider, gateway or camera is involved; these tone checks do not establish speech intelligibility or calibrated loudness.

## HA preservation and configuration reloads

Every NUC deployment preserves HA by default, including continuous rollout.
HA's systemd `ExecReload` sends SIGHUP, which stops and restarts HA. Keep that
signal behavior unchanged. A necessary HA restart requires Edmund's explicit
approval for the exact revision, separately from host-change or shipping permission. The manual
workflow defaults `preserve_ha=true`; shipping requests
and `hey nuc revision` do the same. The legacy `--preserve-ha` flag remains valid.
Unpinned worktree activation refuses by default; builds remain available.

The dispatching published source supplies the preservation guard even when the
installed wrapper or selected green rollout target predates it. Under the existing deployment lock, the
guard builds the selected whole-system closure, compares HA and Gatus/receiver
units, drop-ins and activation membership with `/run/current-system`, rejects
pending HA daemon reloads and protected-unit runtime overrides, and checks a dry
activation for HA or dependency changes. This also refuses unrelated receiver
activation or alert-configuration changes bundled into intervening main commits.
It rechecks live main after building and verifies HA's unchanged PID/start after
switch. A refusal is not deployment success and does not authorize disabling
restarts, modifying the live generation or resetting an observation window.

Only automation, script and scene configuration, including labeled domain keys,
can change without changing the HA unit. `hass-reload-config.service` validates
the configuration through HA's API after switch, then calls only changed domains'
`automation.reload`, `script.reload` or `scene.reload` services. Core YAML,
packages, integration dependencies, themes, Lovelace and HA unit changes remain
restart-requiring. Reloading a domain can cancel its running actions, but does
not restart the HA process. Inspect this oneshot's result as well as HA health.

The reload helper retains per-domain applied hashes in its private systemd state
directory. Before each reload POST it records a pending operation. An uncertain
or failed response blocks automatic replay, including on the next deployment.
Inspect the local receipt and HA state before an authorized manual retry; do not
delete the receipt merely to make deployment green. Credentials and raw API
responses are not exported.

The first activation of this reload-trigger policy changes the HA unit and is
therefore refused by the same guard. Applying that migration requires approval for
one HA restart through the manual path below. Until it is activated, preservation is effective
but reloadable configuration still refuses if the old unit would reload HA.

When the requested change truly needs a restart, obtain Edmund Miller's explicit
approval naming the exact full target revision and the Home Assistant restart.
General shipping or deployment approval does not authorize downtime. Isolate
unrelated pending drift. Edmund must post a comment on an issue in this repository
whose complete body is `Edmund Miller explicitly approves Home Assistant restart for <40-character lowercase target SHA>`.
Agents must not post approval comments on his behalf. A conversational approval
without a revision cannot be translated to one or carried across advancing main.
Submit the manual exact-main request with `--ha-restart-authority` in this format:

```text
Edmund Miller explicitly approves Home Assistant restart for <40-character lowercase target SHA>; approval=https://github.com/edmundmiller/dotfiles/issues/<issue>#issuecomment-<id>
```

The shipping client, workflow preflight and host wrapper share one validator.
Each reads the comment from GitHub and requires its canonical permalink, Edmund's
numeric account ID and login, a User author, and the exact approval body. Missing,
deleted, inaccessible, malformed or differently scoped comments fail closed.
An Amp thread link or an operator's self-attestation is insufficient. The receipt
retains the comment reference and sets `preserve_ha=false` explicitly. Direct guarded revision execution uses
`NUC_PRESERVE_HA=false` with the same `NUC_HA_RESTART_AUTHORITY` format. Continuous
rollout, local snapshots, mutable flakes and rollback cannot opt out. The target
must be the exact pinned NUC flake and still match live main under the host lock.
This verifies a GitHub account and its recorded text, not who was at the keyboard;
an agent with write access to that account must still obey the prohibition on
creating consent. Public API reads need no exported host token; unavailable or
rate-limited GitHub approval reads block downtime without blocking HA-preserving
deployment. Inspect an uncertain dispatch before retrying.

The system-level climate capture hook can install without a changed HA package.
Actual HomeKit connection/characteristic internals still require HA-side
instrumentation; see the [capture contract](../../modules/services/hass/README.md#automatic-checker-triggered-snapshots).
Do not claim those fields are captured when running HA reports them unknown.

## Overview

The NUC evaluates and builds its own NixOS configuration. The manual
`Deploy NUC` GitHub workflow uses `hey nuc revision <SHA>` to fetch an exact,
CI-tested commit on the host. Scheduled auto-upgrades are disabled so they
cannot activate unapproved main commits.

For operator deployments, `hey nuc` still syncs the current worktree to an
isolated `nuc:/tmp/dotfiles-worktree-$USER-$HEAD-{clean|dirty}-$UUID` snapshot
when called off-host. On the NUC it rebuilds the local checkout. Both paths
use `--max-jobs 1` to limit concurrent builds.

The canonical host source of truth is
`/Users/emiller/.config/dotfiles/hosts/nuc/default.nix` (tracked as
`hosts/nuc/default.nix`). Reusable Hermes runtime behavior is sourced from
`/Users/emiller/src/personal/agents-workspace`; generated profiles, systemd
units, and live Hermes homes are deployment artifacts, not configuration
sources. The gateway ownership patch is maintained at
`/Users/emiller/src/personal/agents-workspace/patches/hermes-agent/0006-gateway-cron-executor-ownership.patch`
and is consumed by the dotfiles overlay after the matching flake input is
landed.

## Prerequisites

- For direct `hey nuc` deployments, SSH access to `nuc` (configured in
  `~/.ssh/config` via home-manager) and Tailscale connected
- For GitHub deployment from an orb, GitHub Actions dispatch/read access to
  `edmundmiller/dotfiles`; the workflow supplies its own tailnet access
- `/var/lib/opnix/secrets/githubNixToken` materialized by `opnix-secrets.service`
- A clean, committed working tree for `dry-activate`, `test`, or `switch`

Private `github:` flake inputs use `nix-private-github`. It reads the root-only
opnix credential and supplies Nix `access-tokens` without logging the token.
`hey nuc`, including revision deployment, and local NUC `hey re` use this wrapper.
Darwin `hey re` obtains the same narrow credential from the local `gh` keyring.
For a mutating remote dotfiles rebuild, the wrapper resolves `origin/main` over
Git transport and replaces the mutable `github:edmundmiller/dotfiles#...`
reference with that exact commit before Nix runs. A failed lookup or malformed
revision aborts before activation, so an API-rate-limit failure cannot select a
different cached dotfiles revision.

Before direct SSH checks or host mutations, verify the target identity and
abort unless the remote hostname is exactly `nuc`. GitHub deployments perform
this check inside `hey nuc revision`; the dispatching orb does not run it:

```bash
set -euo pipefail
ssh nuc '
  set -eu
  hostname="$(hostname)"
  uname="$(uname -a)"
  printf "hostname=%s\nuname=%s\n" "$hostname" "$uname"
  test "$hostname" = "nuc"
'
```

Mutating NUC rebuilds (`dry-activate`, `test`, `switch`, and `boot`) share the
NUC-side lock `/run/lock/nixos-deploy.lock`. Worktree deploys also send their
HEAD and merge-base; the wrapper compares them with live GitHub `origin/main`
before activation. Old synced snapshots without metadata and stale worktrees
are rejected. Every synced snapshot carries a fail-closed
`system.configurationRevision` with the exact dotfiles and agents-workspace
revisions. Dirty worktrees are refused for activation; `build`, `vm` and `validate` remain
available for testing, carry a `-dirty` provenance marker, and do not take the
activation lock. Unique remote directories keep concurrent syncs from interleaving before
the activation lock is acquired. Each run prunes older revision-scoped
snapshots before syncing so at most five recent snapshots remain for follow-up
checks; legacy task directories do not match the cleanup boundary. An active
run holds a snapshot lease that pruning skips, then releases the lease and
re-prunes on remote-command exit. Abandoned leases age out after 24 hours.

If a deploy is rejected, update the worktree from `origin/main`, rebuild, then
retry. Inspect contention without deleting lock files:

```bash
set -euo pipefail
ssh nuc '
  set -eu
  hostname="$(hostname)"
  uname="$(uname -a)"
  printf "hostname=%s\nuname=%s\n" "$hostname" "$uname"
  test "$hostname" = "nuc"
'
ssh nuc "sudo cat /run/lock/nixos-deploy.lock.owner"
```

The owner file includes caller, PID, time, working directory, and source
commits. Process exit or interruption releases the kernel lock; the next owner
overwrites stale diagnostics safely. After explicit review, bypass only the
stale-source check with `NUC_DEPLOY_ALLOW_STALE=1 hey nuc-wt switch`; the shared
lock still applies.

## Prepare an agents-workspace pin

Use a clean dotfiles checkout and a clean agents-workspace checkout:

```bash
hey agents:prepare --workspace "$HOME/src/personal/agents-workspace"
```

This updates only the local `flake.nix` pin and `flake.lock`. The workspace HEAD
must already be available from GitHub for the lock update to resolve it. The
command does not pull, rebase, commit, push, build on the NUC or activate a host.
Review both files after success. If the lock update fails, inspect the local
pin changes before retrying; the command may have changed `flake.nix`.

The former `agents-rollout` and `deploy:agents` commands are removed. Callers
must separate local pin preparation from publication and deployment. Publish
through [candidate CI](candidate-ci.md), then request deployment separately
through the exact-revision workflow below. External agents-workspace wrappers
must use these separate boundaries rather than invoking the retired rollout.

## Manual GitHub deployment

To apply the requested NUC change, select **Deploy NUC** in Actions and
dispatch on `main`, supplying the exact published SHA as `expected_sha`.
There is no second approval in the `nuc` environment.
Anyone with permission to dispatch this workflow can deploy an eligible commit.
The first step rejects a missing, malformed, or mismatched SHA before checkout
or tailnet enrollment. The workflow deploys only when the requested SHA equals
the commit captured at dispatch. It requires the latest main-push CI run for
that exact commit to have completed successfully. Missing, failed, or running
CI blocks deployment. If main moves before the NUC acquires its deployment
lock, the exact request stops; with standing rollout enabled, the
[continuous rollout](#continuous-rollout) route catches up instead.

Tailscale trusts only this repository's `deploy-nuc.yml` workflow on main,
running through `workflow_dispatch` in the `nuc` environment on GitHub-hosted
runners. The tailnet stack owns that OIDC trust and the `tag:github-nuc-deploy`
policy. It permits only TCP 22 to `tag:nuc` and Tailscale SSH as `emiller`.
No Tailscale secret or SSH private key is stored in GitHub. `emiller` has sudo
deployment authority, so this is privileged host access despite the non-root
SSH login. Existing member, server, and Amp network access remains unchanged.

The workflow calls `hey nuc revision <SHA>`. That command checks the remote
hostname, requests a pinned GitHub flake build through `nix-private-github`,
then verifies both deployed repository revisions, SSH/Tailscale service state,
and the absence of an active or enabled auto-upgrade timer. It prints failed
systemd units for follow-up; it does not prove every application is healthy.
The workflow serializes deployments without cancelling an active run. The
host lock also excludes concurrent operator deployments. Interrupted builds
can fail the job; inspect the live generation before retrying.

### Read-only Home Assistant diagnostics

For a requested inspection, dispatch the same workflow on `main` with
`operation=ha-diagnostics` and `expected_sha` set to the exact workflow revision.
This mode retains the exact-main CI and existing OIDC checks, but skips activation
and the deployed-revision announcement. It prints the running host revision and
HA service metadata, then streams the tested `hass-health.py` reader through the
existing SSH connection. NUC's `uv` runs the reader with its declared dependency;
this can populate the tool cache but does not activate a system configuration.

`incident_since_hours` selects a 2-hour default, 24-hour or 48-hour journal window.
The incident reader exports categorized lifecycle, Roomba scope, known exception
classes and error codes, never raw messages. Its general and focused HA event
tails are each capped at 300 records with omitted counts. An integration/library
log is not entry-specific evidence; absent events do not prove health.

For Roomba, the reader also reads saved entry addresses on-host and reports only
entry IDs, route type/gateway presence, cached neighbor states and existing MQTT
socket states. It runs no DNS lookup, LAN scan or device connection. Only saved
RFC1918 IPv4 addresses are supported; unavailable evidence stays unknown. Raw
addresses, device names, MACs and credentials never leave the host. Journal
address matches refer to the current saved configuration, not historical address
ownership or the entry that emitted a library-wide error. An empty neighbor or
socket result does not prove a vacuum is offline. Nothing edits `.storage`.

The existing HA token stays in `/run/agenix/ha-hermes-token`. The report omits
config-entry titles and data, trace payloads, and free-form errors. It includes
enabled integration states and active Repairs, without dismissing them. With
`--failure-details`, this diagnostic also reads at most ten failed retained traces
and exports step metadata and categorized errors, never error text or variables.
A denied or evicted detail remains unknown without clearing the trace failure.
The timer-driven checker does not request these extra reads. `--pura-area AREA`
additionally reads current Pura registry targeting prerequisites for that area.
Manual workflow input `pura_target_diagnostics=true` opts into inspecting
`living_room`, the arrival script's configured area; its default is false.
It compares that area with the latest retained arrival-script trace and reports
current entity membership, enablement, area-target eligibility and serial-number
presence. Hidden and non-primary entities are excluded from area candidates, as
in HA's area expansion. A different trace target remains unknown. No raw trace
configuration, serial values, fragrance state or device IDs are exported. This
is not a service call or proof of incident-time registry membership. Normal
timer checks are unchanged.
The workflow summary preserves the JSON report. Exit codes remain `0` for healthy,
`1` for observed failures, and `2` for incomplete inspection. A retained Backup
Repair can therefore make a successful inspection report an unhealthy result.
Physical device behavior and restic freshness still need separate checks.

For the separately approved `climate.master_suite` investigation, use
`operation=ha-climate-diagnostics`, the exact current `expected_sha`, and all
mutation flags false. This isolated branch does not repeat the consumed history
extraction or activate a revision. It reads the entity registry's platform and
linked config entry, then categorizes retained warnings/errors in bounded windows
around the November 10, 2026 failures. Credentials, titles, attributes and raw
messages stay on NUC. Entity/config-entry matches are distinct from integration-wide
errors; signature categories do not prove a cause. Retention is aggregated across
the windows, not verified for each outage. Separate traceback records are not
reconstructed, so categories can be missed. Zero matches do not prove absent errors.
Empty or inaccessible retention
returns `2`, preserving a successful mapping when possible. This branch neither
changes nor dismisses the dated Backup Repair. It needs publication of the reader
and workflow, not host deployment.

### Climate recurrence preparation

`operation=ha-climate-recurrence` is a separate, manual read; it does not reuse
the consumed historical requests. Publication and each capture need explicit
authority. Record a unique capture claim, exact published main SHA, latest passing
exact-main CI, unchanged diagnostic/monitor sources and absence of a competing
shared workflow before dispatch. Never cancel another owner's work. Leave all
mutation flags false. One dispatch takes one snapshot; no automatic waiting,
second snapshot, retry, schedule, or monitor is added. A recovery snapshot needs
its own allowance, with at most two snapshots for an explicitly approved incident.

Use existing checker evidence naming the thermostat or a human-reported
recurrence, not aggregate failures alone. `climate_entity` selects
`climate.master_suite` by default or `climate.main_floor` for a floor incident.
The automatic checker-triggered capture remains fixed to `climate.master_suite`.
Supply `incident_start` and
`incident_cutoff` as explicit UTC ISO timestamps ending in `Z` or `+00:00`.
Neither bound may be in the future. Optional `recovered_at` must fall within
those bounds. The reader adds a five-minute lead and, when recovery is reported,
up to five minutes after recovery, limited by the cutoff and a **30-minute total**
window. Longer incidents retain only the first 30 minutes including the lead;
the output marks truncation and whether the recovery margin was included.
No reported recovery is labeled unrecovered at the supplied cutoff, not proof
of the entity's later state. Times are exported in UTC and America/Chicago.

The supported fixed-entity state API and registry/config-entry APIs export only
state, update times and allowlisted mapping/disabled flags. That current snapshot
does not establish state or mapping during an earlier outage. Retained HA and
checker journals are restricted to the same window, with counts and first/last
retained timestamps; at most 100 categorized events and 100 checker reports are
exported, with omitted counts. `aiohomekit` library warnings/errors are separate
from mapped-component and entity/config-entry text matches. Only traceback text
inside the same journal message is associated. Missing categories, sparse
retention, separate traceback records and library-wide attribution cannot prove
absent errors or physical cause. This does not query Gatus again or rescore the
completed assessment; use its existing timing evidence for alignment.

No device maker/model or entity-to-endpoint association is established by this
export. Socket, route and neighbor collection is therefore disabled and reported
as unknown. The recurrence branch also skips the shared action's optional ping.
It does not change live logging/settings, probe a device, reconnect, reload,
restart, activate a revision or dismiss the dated Backup Repair. No recurrence
or live capture is implied by local preparation or publication.

### One-time Bluetooth recovery

When the requested repair needs a Bluetooth restart, use `operation=ha-diagnostics`
and `restart_bluetooth=true`, keeping `orb_pilot=false`. The restart flag defaults
to false and has no effect in deployment mode. This interrupts BLE connections
and discovery, but does not request an HA restart, configuration activation,
config-entry change, or Repair dismissal.

The recovery step verifies the NUC hostname, restarts only `bluetooth.service`
once, checks it is active, and verifies the host revision and HA PID are unchanged.
It then waits 660 seconds before the normal read-only inspection. HA 2026.11 caps
its setup-retry backoff at 600 seconds; the additional minute allows setup to run.
The health report retains its actual unhealthy or unknown result, including the
Backup Repair, even when the Bluetooth restart itself succeeds.

### Ship from an Amp orb

Use [main-first publication](candidate-ci.md) for task changes. Run affected local checks, reconcile onto main, push normally and report its exact CI run. Do not wait for a candidate branch or register a Ship request. Publication does not require NUC access or a cross-task deployment slot.

When independently enabled, [continuous rollout](#continuous-rollout) catches the NUC up to green main. Main may be red or pending without making that revision eligible for activation. The rollout owns its pinned target, host lock, no-downgrade guard, provenance and health report. GitHub retains those reports, but durable Amp deployment notifications are not configured. A push or green CI is not proof of host activation.

For publication-only work, add `NUC-Rollout: publication-only` to every task commit before pushing. It does not trigger a rollout by itself, but the next eligible revision can include it. A `hold` trailer stops rollout before a commit when the user requires that stronger boundary. Never set or change `NUC_ROLLOUT` as part of shipping a task.

Orbs use GitHub's existing tailnet identity rather than provisioning SSH or joining the tailnet themselves. An explicit exact deployment remains available below when standing rollout is disabled or a special operation is approved. That authority stays exact and does not expand to later main. Retain original approval references, request claims and run links. Do not keep an Orb active to wait for CI; archival stops that thread's notifications, not GitHub rollout. Missing reporting is a named limitation.

#### Manual exact-main requests and special deployment options

The `nuc_shipping.py` route below requests one already published exact revision or explicitly approved pilot/monitor operations. Routine continuous rollout needs no per-task dispatch. Do not request a duplicate exact activation merely because a rollout is still pending.

GitHub owns CI waiting and activation. The agent's submission stage ends after
publishing the authorized revision, handing off one bound deployment request,
and establishing completion reporting. It does not require CI to have started
or finished. Only `workflow_dispatch` requests this exact deployment. A push or CI event alone grants no activation authority; the continuous route instead relies on the separately approved repository variable.

Keep the same owner thread and existing schema-v2 agent-run receipt. Record the
original host-change request as deployment authority, without a second approval.
Publication still needs its own authority. For push-only or no-deploy,
submit no deployment request. The optional `request --no-deploy` command records
that decision offline and prevents a later replay from silently rearming it.

```bash
published_sha="$(git rev-parse HEAD)" # The exact commit just published.
python3 scripts/nuc_shipping.py --receipt "$receipt" request \
  --sha "$published_sha" --thread "$owner_thread" \
  --deployment-authority "$authorization_reference"
```

For the explicitly approved HA runtime monitor rollout, add `--ha-monitor`.
This default-off flag validates local Gatus availability and the host-only HA
credential, then arms the monitor before activation. After activation it verifies
two automatic timer runs and fresh successful Gatus probes. It cannot change on
a replay of a recorded request. Later `operation=ha-monitor-diagnostics` runs
only read Gatus history and local HA health aggregates. No notification channel
or Healthchecks check is created or changed. See the [HA monitoring contract](../../modules/services/hass/README.md#continuous-runtime-monitoring).

The request command checks current main, records a pre-dispatch claim, and sends
`expected_sha` to the existing workflow. It never reads or waits for CI. An
authentication failure before dispatch leaves `request_pending`, which can be
retried. An uncertain API result or process crash leaves `dispatch_unknown`.
Duplicate calls reconcile that claim rather than issuing another request:

```bash
python3 scripts/nuc_shipping.py --receipt "$receipt" reconcile
```

A single match by workflow, requested-SHA title, actor, and dispatch time records
the run URL. Do not filter only by head SHA: a raced dispatch has a different
captured head but the same requested-SHA title. Missing or ambiguous matches
require investigation, never automatic redispatch. Preserve the claim even when
no run appears. Keep one receipt and owner; do not copy it between executors or
write it concurrently with other receipt commands.

The read-only `wait-for-ci` job rejects a captured-head mismatch before doing
anything else. It checks current main and the latest exact-SHA `ci.yml` main-push
run every 30 seconds for 180 attempts, with a 95-minute job timeout. Missing or
running CI waits; failure, cancellation, malformed responses, or moved main
stops the request. It never searches for an older successful attempt. Waiting
uses Linux runner minutes but no checkout, Nix, NUC environment, or OIDC token.

Only successful waiting allows the deployment job to start. That job repeats
the requested-SHA, current-main, and latest-CI checks before checkout or tailnet
enrollment, then retains the existing provenance and host-lock guards. A rerun
starting after the wait, or a main race, cannot substitute another revision.
Failed or timed-out requests do not automatically retry deployment. Reconcile
their actual outcome before an explicitly authorized retry.

Use Amp's native subscriptions for reporting, not for dispatch. Confirm active
listeners for `ci.yml` and `deploy-nuc.yml`, `filter_kind: "ci"`, exact commit,
and `destination: "this-thread"`; automatic pushed-head listeners also need
`automatic: true` and `branch: "main"`. For a raced deployment, watch its actual
captured head and retain its requested SHA separately. Save listener IDs and the
run URL in the existing receipt's closeout evidence after the request command
finishes. If setup fails, record a reporting blocker; the already accepted
workflow can still deploy. Do not redispatch to repair a listener.

Return **Published; deployment request handed to GitHub** when submission and
reporting are established. Keep the receipt and checkout for the result. No
Orb-side CI watcher, sleep loop, or repeated polling is needed. A notification
starts result inspection: read the saved deployment run and its latest attempt,
check its identity and conclusion, then inspect logs before normal closeout.
CI notifications cannot authorize another dispatch. Submission is not deployment
success, and ending a turn does not prove the Orb paused or establish savings.

To revoke an already submitted request, cancel the identified GitHub workflow
and verify its outcome. `--no-deploy` does not cancel accepted work and refuses
to relabel it as skipped. Cancellation during activation may leave a generation
active; inspect the NUC state before reporting that deployment was prevented.

The successful workflow verifies both active repository revisions and basic
host services. Use its logs for that evidence without requiring orb SSH.
Report failed units and any task-specific runtime checks the workflow does not
cover separately. Missing Actions permissions are an access blocker, not a
reason to provision SSH credentials or change tailnet policy.

The repository-owned replacement Ship prompt is [`.agents/ship.md`](../../.agents/ship.md).
Publishing these files does not update Amp's project setting or its hosted Done
skill. Read and preserve the live prompt, then apply the replacement only with
project-setting authorization. Publish the whole Done bundle separately using
the [delivery runbook](../agents/done-delivery.md). The request-handoff prompt
must replace the old synchronous Ship contract before claiming Orb savings.

### Enable deployment

These are live operations and require rollout authorization:

1. Create the dotfiles `nuc` GitHub environment before publishing the workflow
   or issuing its identity. Leave required reviewers empty, disallow admin bypass,
   and restrict deployment branches to `main` with no deployment tags.
2. Publish the tailnet and dotfiles changes and wait for exact-head CI. Bootstrap
   the installed deployment wrapper and disabled upgrade timer with an
   authorized `hey nuc` from that clean, published dotfiles revision. Older
   installed wrappers reject `--nuc-deploy-expected-main`, so the new Actions
   path fails closed until this bootstrap completes.
3. In tailnet, review the plan and apply the ACL and `GithubNucDeployIdentity`
   in Alchemy `TailnetAccess/prod`. Follow its private creation-journal and
   recovery requirements. Never import or reactivate the retired OpenTofu owner.
4. Set environment variables `TS_CLIENT_ID` and `TS_AUDIENCE` from the tailnet
   outputs `github_nuc_deploy_tailscale_client_id` and
   `github_nuc_deploy_tailscale_audience`. Neither value is a secret.
5. Recheck the environment protections and dispatch **Deploy NUC** on `main`
   with the published commit as `expected_sha`.
   The workflow checks exact-head CI again without a separate reviewer prompt.
   Inspect the job's provenance and service output before calling rollout done.

Preparation on 2026-10-17 passed the selected `hey check` suites, nine simulated
workflow-gate cases and the gate against current-main CI. NUC provenance
integration passed in a disposable snapshot using local Git transport for the
two private inputs, with their original revisions and NAR hashes verified.
The evaluated candidate has `system.autoUpgrade.enable = false`.

### Completed rollout, 2026-10-18

The [rollout thread](https://ampcode.com/threads/T-01a14b43-6b29-72ad-835b-c035c28e18a4)
published the deployment code and applied access through Alchemy. At rollout,
the protected `nuc` environment required Edmund's review, allowed self-review,
forbade admin bypass, and accepted only the `main` branch with no deployment tags.

On 2026-10-25, the required-reviewer rule was removed to eliminate the second
approval after an authorized dispatch. No deployments were pending when it
changed. The environment identity, variables, main-only branch policy, and
disabled admin bypass were preserved. The workflow, OIDC trust, exact-head CI,
and host deployment guards were unchanged. This does not provide direct SSH
access to an orb that lacks NUC connectivity. To restore the reviewer gate,
add GitHub user `edmundmiller` with ID `20095261` as a required reviewer and
allow self-review, preserving the other environment settings.

[Dotfiles 9d2be19](https://github.com/edmundmiller/dotfiles/commit/9d2be198757b314185ed57c9da79af967ceae121)
passed [exact-head CI](https://github.com/edmundmiller/dotfiles/actions/runs/39078566020)
and a full NUC system build before the authorized `hey nuc` bootstrap installed
generation 1499. The build required static Opus for the pinned OMP version and
removal of duplicate Hermes dependency/patch handling. Linux CI now uses the
same existing private-input credential as Darwin. No tests or deployment guards
were bypassed. Publication used the repository's existing admin exception for
obsolete required check names; deployment still required successful `ci.yml`.

After Edmund's environment approval, the first
[Deploy NUC run](https://github.com/edmundmiller/dotfiles/actions/runs/39081819217)
succeeded on attempt 1. Its logs verify fresh GitHub OIDC enrollment, Tailscale
SSH to `nuc`, and host-side fetch, build and activation of that exact revision.
The deployed agents-workspace revision was
`18ff9a586a01dd4f8b3276729a6cf273ac509cf5`. The guarded wrapper was installed,
SSH and Tailscale were active, the automatic-upgrade timer was absent, and the
workflow reported no failed system units. Tailscale logout also succeeded.
These checks establish the deployment path, not every application's functionality.

To revoke CI access, remove its SSH/network grants through the tailnet stack.
The federation is retained on declaration removal, so deleting its declaration
alone does not revoke access. Identity deletion needs a separately reviewed
lifecycle change. Existing ephemeral sessions lose policy access when the
grants are removed. Keep operator access available. Recover a bad NixOS
generation through the existing authorized `hey nuc-rollback` procedure;
`hey nuc revision` deliberately refuses older main commits. A rollback to an
older generation may restore its upgrade timer, which must be checked before
leaving the host unattended. Do not restore the wildcard source grant to fix CI.

## Continuous rollout

Routine NUC catch-up runs after publication, not inside it. A host failure
never blocks Ship, CI or the next publication.

**Standing authority.** The repository variable `NUC_ROLLOUT=continuous` enables rollout. Edmund approves that settings change separately; shipping never sets it. Unset or any other value disables rollout, and `paused` revokes it. Routine Ship only publishes to main. No per-task request or approval enables deployment of arbitrary later main; combined-revision rollout relies on this standing authority.

**Opting out.** Commit trailers control rollout:

- `NUC-Rollout: publication-only` stops the commit from triggering activation
  by itself. If every commit since the active revision carries it, the run
  reports `nothing_to_activate`. The commit still rides along with the next
  eligible rollout: a commit on main is never kept off the host. For no-deploy work, add this trailer or `hold` to every task commit before pushing. There is no registered Ship request to enforce or revoke that choice afterward.
- `NUC-Rollout: hold` stops automatic rollout before that commit. Rollout
  resumes after a human deploys an exact SHA at or past it through
  `operation=deploy`.

Unknown trailer values fail closed.

**Triggers and coalescing.** `nuc-rollout.yml` wakes on completed main CI, on
completed Deploy NUC runs, on an hourly sweep, or by hand. It dispatches Deploy
NUC `operation=rollout` once for each unevaluated main head, because the tailnet
identity trusts only `workflow_dispatch`. It never displaces a pending run. The
shared `deploy-nuc` concurrency group serializes runs without cancelling an
active switch. Each rollout picks its target when it starts, so revisions that
landed while a switch was running collapse into a single later rollout.

**Selection** (`scripts/nuc_rollout.py select`). The target is the newest
first-parent commit, at or before live main, that meets all of these:

- Its latest main-push `ci.yml` attempt succeeded. Pending, failed or rerun
  commits fall back to an older green commit.
- It descends from the host's active `dotfiles=` revision.
- It is not past a `hold`.
- It has no `nuc-rollout-failed-<sha>` marker. That marker excludes only its
  exact SHA, so a newer green descendant is the fix-forward retry.

These cases stop instead of selecting:

| Outcome            | Condition                                                                                          |
| ------------------ | -------------------------------------------------------------------------------------------------- |
| `diverged`         | The active revision is unpublished or more than 100 commits behind main. Rollout never downgrades. |
| `blocked`          | A `nuc-rollout-blocked` marker is newer than the last `nuc-rollout-deployed`.                      |
| `current`          | The host already runs live main.                                                                   |
| `nothing_eligible` | No commit qualifies yet.                                                                           |

**Activation guard.** The rollout calls `hey nuc revision <SHA> published`. That
command keeps the exact pinned-flake build, provenance readback and host lock.
Under that lock, the host wrapper's `--nuc-deploy-published` checks that the
target is still reachable from live `origin/main`; it no longer requires the
target to _be_ main. Exact deployments keep `--nuc-deploy-expected-main`.
The workflow rechecks the target's latest main-push CI immediately before calling the host build and activation command. A red newer main does not invalidate an older green target, but a failed or pending rerun of the target itself blocks it.
Hosts running an older wrapper reject the new flag, so an exact deployment of
the implementation must bootstrap it first.

**Failure handling.** After activation, the run always reads the host back:
configurationRevision, `/run/current-system`, `/run/booted-system`, failed
units, and the service units whose state changed during the run. It classifies
the result from that readback, never from the exit status alone:

| Outcome               | Meaning                                 | Next                                                                             |
| --------------------- | --------------------------------------- | -------------------------------------------------------------------------------- |
| `deployed`            | Target active and health checks passed. | Writes `nuc-rollout-deployed`.                                                   |
| `host_busy`           | Lock held; host unchanged.              | Writes `nuc-rollout-deferred`; the next trigger or sweep retries.                |
| `not_activated`       | Previous generation still active.       | Writes `nuc-rollout-failed-<sha>`; fix forward.                                  |
| `activated_unhealthy` | Target active, health failed.           | Writes `nuc-rollout-failed-<sha>`; repair forward or `hey nuc rollback`.         |
| `unknown`             | Neither revision is active.             | Writes `nuc-rollout-blocked`; a human inspects the host or deploys an exact SHA. |

A failed SHA is never redeployed automatically. A successful exact deployment
writes `nuc-rollout-deployed` and clears `blocked`.

**Reporting to Amp.** Every rollout run uploads a `nuc-rollout-report` JSON
artifact and writes a step summary. Both include the target, previous and
active revisions, live main, the classification, changed units with their
state, failed units, the run URL and the next action. Any outcome other than
`deployed`, `current`, `nothing_to_activate`, `nothing_eligible` or
`host_busy` fails the run.

No standing Amp deployment listener is configured. The exposed CI subscription tool requires an exact SHA and cannot follow future `main` revisions. Exact-SHA follow-ups are finite, not durable rollout reporting. Report this notification gap and link the GitHub run rather than claiming Amp will catch every deployment failure. A future standing listener needs supported branch/workflow subscription tooling and separate setup authority. Publishing this policy neither enables rollout nor creates that listener.

**Checks before and after publication.** Before publishing, run affected local `hey check` paths and focused task checks. Hosted CI runs on main after publication; a failure is fixed forward, not a reason to reset main. These checks gate or verify rollout, not task publication:

- exact-main push CI,
- the full NUC toplevel build on the host,
- activation,
- provenance readback,
- HA-runtime email receiver checks,
- changed-unit health.

Darwin, service VM and full NixOS platform suites stay opt-in exactly as
before. None moved, and none was dropped.

## Cron trigger ownership

Systemd is the sole recurring cron executor for Amos Burton, Betty, and
Scintillate. Their `hermes-<profile>-cron-tick.timer` units retain the checked-in
cadence: `OnUnitActiveSec=60s`, `AccuracySec=1s`, and
`RandomizedDelaySec=0s`. The services still invoke `hermes cron tick` (Betty's
existing `flock` wrapper remains in place); the timer cadence and direct CLI
path are unchanged.

Those three host-owned Hermes profiles set `cron.gateway_ticker=false`. Their
gateway services remain enabled for interactive Buzz conversations, but the
gateway does not start an in-process cron ticker. This setting is limited to
the timer-owned profiles; it does not alter Anne or Finn, the Desktop cron
ticker, or a direct `hermes cron tick` invocation.

Each timer service's `ExecStartPost` atomically publishes its fixed profile
path (`/var/lib/hermes-<profile>/.hermes/cron/executor.json`, also exported as
`HERMES_HOME`) with `kind=systemd`, its exact timer unit, `heartbeat_at`, and
`max_age_seconds=180`. `hermes cron status` and
`hermes cron list` treat that marker as authoritative when the profile has
`cron.gateway_ticker=false`: a fresh marker means the host executor is healthy;
a stale, invalid, or missing marker is unhealthy even when the gateway process
is running.

After a deployment, read back all three markers and machine-check the timer,
service, gateway, and `hermes cron status` ownership state. The JSON must name
the matching timer, contain a recent `heartbeat_at`, and set
`max_age_seconds` to `180`. Run the identity check before any of these SSH
commands; it aborts if the alias resolves to anything other than `nuc`:

```bash
set -euo pipefail
ssh nuc '
  set -eu
  hostname="$(hostname)"
  uname="$(uname -a)"
  printf "hostname=%s\nuname=%s\n" "$hostname" "$uname"
  test "$hostname" = "nuc"
'
readback_dir="$(mktemp -d)"
trap 'rm -rf "$readback_dir"' EXIT
profiles=(amosburton betty scintillate)
timer_units=(
  hermes-amosburton-cron-tick.timer
  hermes-betty-cron-tick.timer
  hermes-scintillate-cron-tick.timer
)
service_units=(
  hermes-amosburton-cron-tick.service
  hermes-betty-cron-tick.service
  hermes-scintillate-cron-tick.service
)
gateway_units=(
  hermes-gateway-amosburton.service
  hermes-gateway-betty.service
  hermes-gateway-scintillate.service
)
for index in "${!profiles[@]}"; do
  profile="${profiles[$index]}"
  hermes_home="/var/lib/hermes-${profile}/.hermes"
  timer="${timer_units[$index]}"
  service="${service_units[$index]}"
  gateway="${gateway_units[$index]}"
  ssh nuc "sudo cat \"$hermes_home/cron/executor.json\"" >"$readback_dir/$profile.marker"
  ssh nuc "systemctl show \"$timer\" -p Id -p LoadState -p ActiveState -p UnitFileState -p OnUnitActiveUSec -p AccuracyUSec -p RandomizedDelayUSec" >"$readback_dir/$profile.timer"
  ssh nuc "systemctl show \"$service\" -p Id -p LoadState -p ActiveState -p Type -p User" >"$readback_dir/$profile.service"
  ssh nuc "systemctl show \"$gateway\" -p Id -p LoadState -p ActiveState -p UnitFileState -p MainPID" >"$readback_dir/$profile.gateway"
  ssh nuc "sudo -u emiller env HOME=\"/var/lib/hermes-${profile}\" HERMES_HOME=\"$hermes_home\" hermes cron status" >"$readback_dir/$profile.status"
done

python3 - "$readback_dir" <<'PY'
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys

readback_dir = Path(sys.argv[1])
profiles = ("amosburton", "betty", "scintillate")


def properties(path):
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        key, value = line.split("=", 1)
        values[key] = value
    return values


def seconds(value):
    if value in {"0", "0us"}:
        return 0.0
    units = {"us": 1e-6, "ms": 1e-3, "s": 1.0, "min": 60.0, "h": 3600.0}
    match = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)(us|ms|s|min|h)", value)
    if not match:
        raise AssertionError(f"unparseable systemd duration: {value!r}")
    return float(match.group(1)) * units[match.group(2)]


now = datetime.now(timezone.utc)
for profile in profiles:
    timer_name = f"hermes-{profile}-cron-tick.timer"
    service_name = f"hermes-{profile}-cron-tick.service"
    gateway_name = f"hermes-gateway-{profile}.service"
    marker = json.loads((readback_dir / f"{profile}.marker").read_text(encoding="utf-8"))
    assert marker["kind"] == "systemd", marker
    assert marker["unit"] == timer_name, marker
    assert marker["max_age_seconds"] == 180, marker
    heartbeat = datetime.fromisoformat(marker["heartbeat_at"])
    assert heartbeat.tzinfo is not None, marker
    age = (now - heartbeat).total_seconds()
    assert -5 <= age <= marker["max_age_seconds"], (profile, age, marker)

    timer = properties(readback_dir / f"{profile}.timer")
    assert timer["Id"] == timer_name, timer
    assert timer["LoadState"] == "loaded", timer
    assert timer["ActiveState"] == "active", timer
    assert timer["UnitFileState"] == "enabled", timer
    assert seconds(timer["OnUnitActiveUSec"]) == 60, timer
    assert seconds(timer["AccuracyUSec"]) == 1, timer
    assert seconds(timer["RandomizedDelayUSec"]) == 0, timer

    service = properties(readback_dir / f"{profile}.service")
    assert service["Id"] == service_name, service
    assert service["LoadState"] == "loaded", service
    assert service["Type"] == "oneshot", service
    assert service["User"] == "emiller", service

    gateway = properties(readback_dir / f"{profile}.gateway")
    assert gateway["Id"] == gateway_name, gateway
    assert gateway["LoadState"] == "loaded", gateway
    assert gateway["ActiveState"] == "active", gateway
    assert gateway["UnitFileState"] == "enabled", gateway
    assert int(gateway["MainPID"]) > 0, gateway

    status_text = (readback_dir / f"{profile}.status").read_text(encoding="utf-8")
    assert f"External cron executor is running: {timer_name}" in status_text, status_text
    assert "Jobs fire through the host-managed systemd timer" in status_text, status_text
    assert "External cron executor is not running" not in status_text, status_text
    assert "Gateway is not running" not in status_text, status_text
PY
```

## Deploy

```bash
set -euo pipefail
ssh nuc 'set -eu; hostname="$(hostname)"; uname="$(uname -a)"; printf "hostname=%s\nuname=%s\n" "$hostname" "$uname"; test "$hostname" = "nuc"'
# Standard deployment
hey nuc

# Preview from the same remote-evaluation path
hey nuc dry-activate
```

## Dry Run (Preview Changes)

```bash
set -euo pipefail
ssh nuc 'set -eu; hostname="$(hostname)"; uname="$(uname -a)"; printf "hostname=%s\nuname=%s\n" "$hostname" "$uname"; test "$hostname" = "nuc"'
hey nuc dry-activate
# Equivalent compatibility aliases:
hey deploy-dry nuc
hey deploy-check
```

## Verify Deployment

After deploying, verify the NUC is healthy:

```bash
set -euo pipefail
ssh nuc 'set -eu; hostname="$(hostname)"; uname="$(uname -a)"; printf "hostname=%s\nuname=%s\n" "$hostname" "$uname"; test "$hostname" = "nuc"'
# Quick system status
hey nuc-status

# Check specific services
ssh nuc "systemctl status home-assistant"
ssh nuc "systemctl status hermes-scintillate-desktop-dashboard.service"

# Check current generation
ssh nuc "sudo nix-env --list-generations --profile /nix/var/nix/profiles/system | tail -3"

# Prove the deployed dotfiles and agents-workspace revisions. The
# configurationRevision value must equal:
# dotfiles=<deployed dotfiles HEAD>;agents-workspace=<locked input revision>
expected_dotfiles="$(git rev-parse HEAD)"
expected_agents="$(nix flake metadata --json | jq -r '.locks.nodes["agents-workspace"].locked.rev')"
expected_revision="dotfiles=$expected_dotfiles;agents-workspace=$expected_agents"
ssh nuc "/run/current-system/sw/bin/nixos-version --json" \
  | jq -e --arg expected "$expected_revision" '.configurationRevision == $expected'
ssh nuc "readlink -f /run/current-system"

# View recent logs for a service
hey nuc-logs home-assistant.service 30
```

## Amp Remote Runner

The NUC discovers Git checkouts up to two levels below `/home/emiller/src`,
including `fg/nascent-manuscript-main`, and explicitly serves
`/home/emiller/.config/dotfiles`. Both directories must exist before starting
the service. Amp's official installer owns
the mutable, self-updating CLI under `~/.amp/`; Nix owns the persistent
`amp-nascent-manuscript-runner.service`. Do not replace the unrelated CLIamp
package or copy Amp credentials from another host.

Bootstrap a new NUC home once, then complete Amp's displayed browser flow:

```bash
set -euo pipefail
ssh nuc 'set -eu; hostname="$(hostname)"; uname="$(uname -a)"; printf "hostname=%s\nuname=%s\n" "$hostname" "$uname"; test "$hostname" = "nuc"'
ssh -t nuc 'curl -fsSL https://ampcode.com/install.sh | bash && ~/.amp/bin/amp login'
```

After login and `hey nuc`, verify the service, runner identity, and checkout:

```bash
ssh nuc 'systemctl is-active amp-nascent-manuscript-runner.service'
ssh nuc 'systemctl show amp-nascent-manuscript-runner.service -p User -p WorkingDirectory -p ExecStart -p NRestarts'
ssh nuc '~/.amp/bin/amp version'
ssh nuc '~/.amp/bin/amp runner dirs list --runner-id nuc'
ssh nuc 'git -C ~/src/fg/nascent-manuscript-main status --short --branch'
```

The runner appears on ampcode.com as `nuc` and allows remote terminal control.
The systemd service retains its original name. Discovery rescans every minute; hidden directories and
symlinks are skipped, so dotfiles is supplied explicitly. Directories previously
added at runtime from the old manuscript working directory must be added again
from the new `~/src` working directory.

Amp updates itself in the background and restarts into new versions when idle.
If authentication expires, stop the service, run
`~/.amp/bin/amp login` interactively, and start it again. The runner inherits no
forwarded SSH agent, so GitHub fetch and push remain host-side operations until
the NUC has its own approved GitHub credential.

### Shared workspace runner

`amp-shared-runner.service` runs as the dedicated `amp` system user and appears
as `nuc-shared`. The personal `nuc` runner above remains private and unchanged.
The shared runner discovers separate checkouts under `/var/lib/amp/workspaces`.
Its home, CLI installation, and login state live under `/var/lib/amp`, with mode 0700. It has no supplementary groups or sudo access. The service hides `/home`,
`/root`, and `/run/user`, makes the rest of the filesystem read-only except its
state directory and private temporary directories, and blocks privilege escalation.

After an authorized `hey nuc` deployment creates the account, bootstrap it
interactively. The service skips startup until its CLI exists. Do not copy
`emiller`'s credentials or checkouts. Run these commands on the NUC only when
authorized to install, authenticate, and enable workspace access:

```bash
sudo systemctl stop amp-shared-runner.service
sudo -u amp -H bash -c 'set -euo pipefail; cd "$HOME"; curl -fsSL https://ampcode.com/install.sh | bash; "$HOME/.amp/bin/amp" login'
# Complete the browser login with the account belonging to the Miller's workspace.
sudo systemctl start amp-shared-runner.service
systemctl is-active amp-shared-runner.service
systemctl show amp-shared-runner.service -p User -p Group -p WorkingDirectory -p ExecStart -p NRestarts
sudo -u amp -H bash -c 'cd /var/lib/amp/workspaces; "$HOME/.amp/bin/amp" runner dirs list --runner-id nuc-shared'
```

In the workspace settings, enable **Allow Members to Share Runners** and set
default thread visibility to the workspace. Confirm `nuc-shared` appears under
**Shared Runners** from another member's account. Clone only approved repositories
as `amp` into `/var/lib/amp/workspaces`, with separately provisioned, narrowly scoped
Git credentials. The service starts in that directory, which is also served when
there are no checkouts yet.

`--amp-env` supplies workspace and project secrets, not personal Amp secrets.
Every member using this runner can read or modify the `amp` user's files and use
its credentials. Members are not isolated from one another. The service sandbox
does not isolate the host network or hide world-readable data elsewhere on the
NUC. Use a VM for untrusted workloads. To stop access immediately, stop
`amp-shared-runner.service`; remove `--share` from its declaration and deploy to
keep it private across restarts.

## Codex Remote Control

Codex remote control deliberately splits ownership. The foreground `codex` command remains
Nix-managed, while the daemon runs the official installer's mutable binary at
`$HOME/.codex/packages/standalone/current/codex`. The source of truth for this boundary is
`modules/agents/codex/AGENTS.md`.

The standalone installer is a one-time bootstrap for each NUC home directory; `hey nuc` does
not install it. On a new home, connect to the NUC and bootstrap remote control:

```bash
set -euo pipefail
ssh nuc 'set -eu; hostname="$(hostname)"; uname="$(uname -a)"; printf "hostname=%s\nuname=%s\n" "$hostname" "$uname"; test "$hostname" = "nuc"'
ssh nuc
curl -fsSL https://chatgpt.com/codex/install.sh | sh
codex remote-control start
codex remote-control pair
```

`pair` prints a short-lived code for the phone. Keep the Nix profile before
`$HOME/.local/bin` in `PATH`; do not remove the Nix Codex package.

Dotfiles do not install a systemd unit for this daemon. After a NUC reboot, run
`codex remote-control start` before pairing if daemon status is not `running`.

Verify both sides of the ownership boundary:

```bash
set -euo pipefail
command -v codex
codex app-server daemon version
```

`command -v` must resolve to `/etc/profiles/per-user/$USER/bin/codex`. Daemon status must
report `running` and a `managedCodexPath` under
`$HOME/.codex/packages/standalone/current/`.

### Project permission profiles

Each trusted project's `.codex/config.toml` owns its named profile:

- `mill-docs` may write `~/mill-docs` and its Git metadata, read
  `~/obsidian-vault`, and cannot read other host files or persist writes there.
- `obsidian-vault` may write `~/obsidian-vault` and its Git metadata. Its
  `.agents`, `.codex`, and `.qmd` policy directories remain read-only.

Both profiles may read the standalone Codex runtime and disable command network,
so fetch and push remain host-side operations.

The writable `~/.codex/config.toml` must trust `/home/emiller/mill-docs` and
`/home/emiller/obsidian-vault`. The bootstrap source is
`config/codex/config.toml`, but existing homes retain local Codex edits. Never
add a legacy `sandbox_mode`; it overrides named profiles.

Litter must start the thread in the target repository with `permissions` omitted
so the project default applies, or set to that project's named profile. A legacy
`sandbox` request overrides the project profile.

Smoke-test the command boundary:

```bash
set -euo pipefail
codex sandbox -C "$HOME/mill-docs" -P mill-docs test -w "$HOME/mill-docs"
codex sandbox -C "$HOME/mill-docs" -P mill-docs test -r "$HOME/obsidian-vault/AGENTS.md"
codex sandbox -C "$HOME/obsidian-vault" -P obsidian-vault test -w "$HOME/obsidian-vault"
codex sandbox -C "$HOME/obsidian-vault" -P obsidian-vault test -w "$HOME/obsidian-vault/.git"
codex sandbox -C "$HOME/obsidian-vault" -P obsidian-vault test -r "$HOME/.codex/config.toml"
(cd "$HOME/obsidian-vault" && qmd status)
```

The repository checks must exit zero, the host-config check must exit nonzero,
and qmd must report `$HOME/obsidian-vault/.qmd/index.sqlite`.

Permission profiles do not constrain hooks, plugins, browser tools, or MCP
services. Both profiles disable inherited `fff`. The vault retains qmd because
the app-server starts it in the vault and `.qmd` is read-only; its explicit
remote MCP services remain independent capabilities.

Recovery:

- Missing managed standalone install: rerun the official installer, then
  `codex remote-control start`.
- Missing `app-server-control.sock`: the daemon did not start; run
  `codex remote-control start` before `pair`.
- `failed to clean up stale arg0 temp dirs`: restore ownership with
  `sudo chown -R "$USER:users" "$HOME/.codex/tmp/arg0"`.

## Buzz community runtimes

The checked-in final state runs Scintillate, Finn, Amos Burton, Anne, and Betty
through `hermes-gateway-<profile>.service` with Hermes' native Buzz adapter.
Each also has a lifecycle-bound `buzz-presence-<profile>.service`. The presence
companion responds to nobody, has typing disabled, and launches `/bin/false`
instead of an agent. No `buzz-hermes-<profile>.service` ACP response lane may
remain active. Orchestrator stays internal with no Buzz identity, listener, or
presence companion.

Every Hermes profile, gateway, cron executor, one-shot automation, and dashboard
uses the same patched Hermes v0.21.0 (`v2026.8.31`) package. Canonical profile
settings enforce `approvals.mode=smart`, `approvals.cron_mode=deny`, automatic
tool-use enforcement, stall guards, Bot Mode protocol, and Hermes-owned loop
warning/hard-stop thresholds. The trusted one-shot lane remains an intentional
YOLO boundary; cron cannot request interactive approval.

The five public bots show a transient Buzz gear reaction while working and one
durable same-thread final response. Tool cards, reasoning, interim text,
streaming deltas, long-running notices, busy acknowledgements, and steering
acknowledgements remain hidden. Approval, clarification, and terminal failure
controls are allowed because they are required to complete or safely stop a
turn. Steering itself remains silent.

Subscriptions and home channels come from the canonical
`/Users/emiller/src/personal/agents-workspace/deployments/nuc/buzz-bindings.nix`.
Betty is ambient in
`meal-planning` and mention-gated in `mill-docs`; every other declared channel
is mention-gated. Amos Burton and Scintillate cron delivery retains
`agent-reports` and `personal-reports`; Betty's routed jobs retain
`meal-planning` and `fitness`. Each profile reuses its existing dedicated
encrypted Buzz identity without sharing private keys.

MillDocs Buzz replies are owned by the dedicated Cloudflare `mill-docs-buzz`
Worker. The NUC keeps only `mill-docs-coding-agent.timer`, which processes typed
Linear feedback and posts authenticated status callbacks. Its rotated encrypted
Buzz identity remains available for repository credentials and queue execution.

### Staged native cutover

The flake exports four deployable canary configurations plus the final `nuc`
configuration. Unselected profiles receive exactly one ACP fallback service
using the shared v0.21.0 package. Expand in this order:

```text
nuc-buzz-scintillate
nuc-buzz-scintillate-finn
nuc-buzz-scintillate-finn-amosburton
nuc-buzz-scintillate-finn-amosburton-anne
nuc
```

At every stage, build before activation and prove that the selected profile has
one native gateway plus presence while its ACP unit is absent. Also prove that
every unselected profile has one ACP unit and its native gateway is disabled.
Never activate a generation with both response lanes for one identity.

The fallback is deliberately permission-denying
(`BUZZ_ACP_PERMISSION_MODE=dont-ask`). The packaged Buzz bridge is patched and
wire-tested to select `reject_once`, never `allow_once`, for this mode. ACP still
cannot provide Hermes' native smart-approval controls and may show Activity
rows. Keep each fallback stage short and run interaction and approval acceptance
only against identities already migrated to native Buzz.

```bash
set -euo pipefail
stage=nuc-buzz-scintillate
ssh nuc 'set -eu; hostname="$(hostname)"; uname="$(uname -a)"; printf "hostname=%s\nuname=%s\n" "$hostname" "$uname"; test "$hostname" = "nuc"'
hey nuc-wt build "$stage"
# Copy the exact NUC_WORKTREE_REMOTE_DIR printed by the build.
remote_dir='PASTE_NUC_WORKTREE_REMOTE_DIR_VALUE_HERE'
ssh nuc "cd '$remote_dir' && sudo nix-private-github nix build --no-link .#checks.x86_64-linux.nuc-hermes-v0210-package"
ssh nuc "cd '$remote_dir' && sudo nix-private-github nix build --no-link .#checks.x86_64-linux.nuc-buzz-hermes-staged-runtime"

# Validate that the staged snapshot evaluates to the exact source revisions
# about to be activated. Do this before dry-activate or switch; a mismatch
# means the build must be discarded and the source synchronized again.
expected_dotfiles="$(git rev-parse HEAD)"
expected_agents="$(nix flake metadata --json | jq -r '.locks.nodes["agents-workspace"].locked.rev')"
expected_revision="dotfiles=$expected_dotfiles;agents-workspace=$expected_agents"
staged_revision="$(ssh nuc "cd '$remote_dir' && sudo nix-private-github nix eval --raw .#nixosConfigurations.${stage}.config.system.configurationRevision")"
test "$staged_revision" = "$expected_revision"

hey nuc-wt dry-activate "$stage"
hey nuc-wt switch "$stage"

ssh nuc "systemctl show hermes-gateway-<profile>.service -p ActiveState -p MainPID -p NRestarts"
ssh nuc "systemctl show buzz-presence-<profile>.service -p ActiveState -p MainPID -p NRestarts -p BindsTo"
ssh nuc "systemctl show buzz-hermes-<profile>.service -p LoadState -p ActiveState"
ssh nuc 'set -eu; for p in scintillate finn amosburton anne betty; do native=0; acp=0; presence=0; systemctl is-active --quiet "hermes-gateway-$p.service" && native=1 || :; systemctl is-active --quiet "buzz-hermes-$p.service" && acp=1 || :; systemctl is-active --quiet "buzz-presence-$p.service" && presence=1 || :; if [ $((native + acp)) -ne 1 ] || [ "$presence" -ne "$native" ]; then echo "$p: native=$native acp=$acp presence=$presence" >&2; exit 1; fi; done'
```

The first stage is package convergence as well as the Scintillate canary.
Because Scintillate deliberately has `restartIfChanged=false`, explicitly
restart it after the switch, then verify the gateway, cron executor, dashboard,
and remaining ACP fallbacks report Hermes v0.21.0 before expanding the selector.

```bash
set -euo pipefail
ssh nuc 'set -eu; hostname="$(hostname)"; uname="$(uname -a)"; printf "hostname=%s\nuname=%s\n" "$hostname" "$uname"; test "$hostname" = "nuc"'
ssh nuc 'sudo systemctl restart hermes-gateway-scintillate.service'
ssh nuc 'sudo podman exec hermes-agent-scintillate hermes --version'
ssh nuc "systemctl show buzz-hermes-finn.service buzz-hermes-amosburton.service buzz-hermes-anne.service buzz-hermes-betty.service -p Environment | grep -E 'BUZZ_ACP_(AGENT_COMMAND|PERMISSION_MODE)='"
ssh nuc "systemctl show hermes-gateway-scintillate hermes-scintillate-cron-tick -p FragmentPath -p ExecStart"
```

If a canary fails, deploy the prior named configuration. Use `hey nuc-rollback`
only if the source state is unavailable. Do not advance the next identity until
service state, routing, and a natural Buzz turn pass.

### Final verification

Verify service ownership after the final deployment:

```bash
set -euo pipefail
ssh nuc 'set -eu; hostname="$(hostname)"; uname="$(uname -a)"; printf "hostname=%s\nuname=%s\n" "$hostname" "$uname"; test "$hostname" = "nuc"'
ssh nuc "systemctl show hermes-gateway-scintillate.service hermes-gateway-finn.service hermes-gateway-amosburton.service hermes-gateway-anne.service hermes-gateway-betty.service -p Id -p ActiveState -p MainPID -p NRestarts"
ssh nuc "systemctl show buzz-presence-scintillate.service buzz-presence-finn.service buzz-presence-amosburton.service buzz-presence-anne.service buzz-presence-betty.service -p Id -p ActiveState -p MainPID -p NRestarts -p BindsTo"
ssh nuc 'test -z "$(systemctl list-unit-files --no-legend "buzz-hermes-*.service")"'
ssh nuc 'test -z "$(systemctl list-units --all --no-legend "buzz-hermes-*.service")"'
ssh nuc 'systemctl show hermes-gateway-orchestrator.service -p ActiveState -p MainPID -p NRestarts'
ssh nuc 'systemctl show mill-docs-coding-agent.timer mill-docs-coding-agent.service -p ActiveState -p NextElapseUSecRealtime'
ssh nuc 'systemctl status buzz-mill-docs-codex.service --no-pager'
ssh nuc "journalctl -u 'hermes-gateway-*.service' -u 'buzz-presence-*.service' -n 100 --no-pager"
```

Expected: all five native gateways and all five presence companions are active
with zero unexpected restarts; no `buzz-hermes-*` ACP unit exists; Orchestrator
is active and internal. `mill-docs-coding-agent.timer` has a future trigger and
`buzz-mill-docs-codex.service` is absent.

In Buzz, test one allowed owner mention per profile. For each, confirm the gear
appears only while working, disappears, and exactly one final response lands in
the originating thread with no Activity/tool/reasoning rows. Also test an
unmentioned post in Betty's `meal-planning` (accepted), an unmentioned post in
Betty's `mill-docs` (ignored), and one unauthorized-author post (ignored). A
tool requiring confirmation must show the native smart approval control rather
than auto-approve.

Create each Hermes identity through the owner-reviewed Buzz flow so the relay
receives the owner attestation and agent-authored profile event. Never reuse a
private key across profiles. Encrypt `BUZZ_PRIVATE_KEY` and `BUZZ_AUTH_TAG`
directly into the matching agenix file; never print either value.

Amos, Betty, and Scintillate accept signed mentions from the owner and the exact
Moni pubkey in the deployment binding. Anne and Finn remain owner-only. All
inherit repository access from
`services.hermes-agent.profiles.<name>.hostPathMounts`; change that canonical
profile boundary instead of adding service-specific paths. Host Docker and
Podman sockets remain inaccessible.

The Mill Docs worker remains owner-only in `mill-docs`.

## Factory Product Pass ACP

The Edmund-only Factory state is `/var/lib/factory-product-pass-edmund`. Its
Nix-managed commands select `claude-opus-5` and never reuse a local Factory
profile:

```bash
set -euo pipefail

# First-time device authentication on the NUC; complete Factory's displayed flow.
ssh nuc 'set -eu; hostname="$(hostname)"; uname="$(uname -a)"; printf "hostname=%s\nuname=%s\n" "$hostname" "$uname"; test "$hostname" = "nuc"'
ssh -t nuc 'cd /var/empty && factory-product-pass-droid'


# Proves only authenticated ACP startup; the agent has no tools and uses /var/empty.
ssh nuc 'set -eu; hostname="$(hostname)"; uname="$(uname -a)"; printf "hostname=%s\nuname=%s\n" "$hostname" "$uname"; test "$hostname" = "nuc"'
ssh nuc factory-product-pass-canary
```

Do not copy Factory credentials or state from another host. Do not create a
Buzz identity or channel until this canary returns an authenticated response.

## Rollback

If the deployment causes issues:

```bash
set -euo pipefail
# Roll back to previous generation
hey nuc-rollback
# Or via SSH
ssh nuc 'set -eu; hostname="$(hostname)"; uname="$(uname -a)"; printf "hostname=%s\nuname=%s\n" "$hostname" "$uname"; test "$hostname" = "nuc"'
ssh nuc "sudo nix-private-github nixos-rebuild --rollback switch"
```

## Common Issues

### SSH connection refused

- Check Tailscale: `tailscale status | grep nuc`
- The NUC may be rebooting after a kernel update

### Service failed to start after deploy

```bash
set -euo pipefail
# Check the service journal
ssh nuc 'set -eu; hostname="$(hostname)"; uname="$(uname -a)"; printf "hostname=%s\nuname=%s\n" "$hostname" "$uname"; test "$hostname" = "nuc"'
ssh nuc "sudo journalctl -u <service-name> --since '5 minutes ago'"
# Roll back while investigating
hey nuc-rollback
```

### Mill Docs Git pull reports invalid LFS pointers

`mill-docs-git-pull.service` validates `HEAD` with `git lfs fsck --pointers`
before pulling. It skips staged, unstaged, or untracked local changes without
stashing them, and retains the unmerged-index and upstream-collision guards.
If pointer validation fails, pause
`mill-docs-git-pull.timer`, preserve the checkout and every stash, then repair
the invalid local history. Do not repeatedly start the service or drop the
existing stashes.

After repair, verify the checkout and resume the timer:

```bash
set -euo pipefail
ssh nuc 'set -eu; hostname="$(hostname)"; uname="$(uname -a)"; printf "hostname=%s\nuname=%s\n" "$hostname" "$uname"; test "$hostname" = "nuc"'
ssh nuc 'cd ~/mill-docs && git lfs fsck --pointers HEAD'
ssh nuc 'sudo systemctl start mill-docs-git-pull.timer'
```

### Private flake authentication fails

From an orb without direct SSH, use Deploy NUC `operation=nix-source-recovery`
with `expected_sha` set to the exact green main workflow revision. It probes
GitHub identity and the pinned Family Ops commit using the existing host token,
logging only HTTP status codes. A 401, 403 or 404 triggers one refresh through
`opnix-secrets.service`, then the same probe. Successful API access must also
pass a source fetch through `nix-private-github`. It does not activate NixOS,
change permissions or replace credentials. Host revision and HA process identity
must remain unchanged. A persistent identity 401 indicates rejected credentials;
identity 200 with commit 404 leaves repository access unresolved. Do not infer
token expiry from an archive 404 alone.

```bash
set -euo pipefail
ssh nuc 'set -eu; hostname="$(hostname)"; uname="$(uname -a)"; printf "hostname=%s\nuname=%s\n" "$hostname" "$uname"; test "$hostname" = "nuc"'
ssh nuc "sudo test -s /var/lib/opnix/secrets/githubNixToken"
ssh nuc "sudo systemctl restart opnix-secrets.service"
```

The source reference is `op://Agents/dl3jytukonjoafedy7rqxisiue/token`. Never
print the materialized value. Verify access through the wrapper:

```bash
set -euo pipefail
ssh nuc 'set -eu; hostname="$(hostname)"; uname="$(uname -a)"; printf "hostname=%s\nuname=%s\n" "$hostname" "$uname"; test "$hostname" = "nuc"'
ssh nuc "sudo nix-private-github nix flake metadata github:edmundmiller/agents-workspace/main"
```

### Gateway restart behavior after deploy

The Scintillate Desktop dashboard is `hermes-scintillate-desktop-dashboard.service`. It binds to all interfaces with username/password authentication; the NUC firewall exposes port 9121 only to the trusted LAN and tailnet. After rotating either dashboard secret, deploy it, then restart the dashboard to load the new value:

```bash
set -euo pipefail
ssh nuc 'set -eu; hostname="$(hostname)"; uname="$(uname -a)"; printf "hostname=%s\nuname=%s\n" "$hostname" "$uname"; test "$hostname" = "nuc"'
ssh nuc "sudo systemctl restart hermes-scintillate-desktop-dashboard.service"
```
