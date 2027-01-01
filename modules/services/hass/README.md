# Home Assistant Module

NixOS module for Home Assistant with Matter, PostgreSQL recorder, Homebridge, and Tailscale access.

Declarative configuration belongs to `edmundmiller/family-ops`, under `infra/home-assistant/`, through Alchemy. The native runtime, secrets, database, backups and host services stay here. HA startup requires the accepted handoff receipt, durable Alchemy state and canonical release links. Dotfiles no longer generates or reloads HA YAML, refreshes its dashboard, sweeps files or assigns device areas.

## Inspect health and traces

After deployment, `hass-health` provides read-only health checks and trace access.
It never calls services, runs automations, dismisses Repairs, or edits `.storage`.
Supply an existing token with `HASS_TOKEN`, `HASS_TOKEN_FILE`, or `--token-file`.
An explicit token file takes precedence over the environment token. HA requires
administrator access for traces; the command is read-only, but the token itself
is not restricted to read-only operations. Remote connections require HTTPS.

On NUC, use the existing agent token without printing its contents:

```bash
hass-health health --token-file /run/agenix/ha-service-token --json
hass-health traces list --domain script --item-id good_morning --token-file /run/agenix/ha-service-token --json
hass-health traces get --domain script --item-id good_morning --run-id RUN_ID --token-file /run/agenix/ha-service-token --json
```

For automations, use `--domain automation` and the Nix automation `id`, not the
entity ID or display name. `traces list` returns the IDs needed by `traces get`.
Listings are newest-first and default to 20 entries; `--limit` accepts 1 through 100.
Trace commands report `status: ok` when retrieval succeeds, even when the run failed. Inspect
`has_error`, `script_execution`, and the step paths for the run's outcome.

`hass-health marketplace-inventory --token-file /run/agenix/ha-service-token --json`
reads installed Marketplace repositories and retained critical-removal records.
It never refreshes the catalog, installs, removes or acknowledges a repository.
The inventory describes Marketplace state, not Nix-managed custom components.
An unavailable API returns `unknown`, not an empty successful inventory.
The `ha-diagnostics` workflow streams the current reader without activating it.
Its inventory step is independent of strict runtime health, so a catalog read
failure does not hide integration, entity, trace or Backup Repair evidence.

Health reports contain a UTC observation timestamp and these checks:

- Running HA version versus the version embedded in the Nix-built command.
  `--expected-version` overrides that expectation for a candidate upgrade.
- Enabled integration states, their unloaded entries, and active, non-dismissed
  Repairs. Entry titles, credentials, and configuration data are omitted.
  Retrying Bluetooth entries include allowlisted `retry_reason_codes` matched
  against upstream errors, never raw error text. An empty list means no known
  signature matched, not that the retry is healthy.
- Availability of both thermostats and the bedtime, goodnight, and morning
  scripts. Repeat `--entity` to replace the default list for one invocation.
- Errors in retained automation and script runs from the last 24 hours.
  `--since-hours` changes that window. No retained runs means `unknown`, not a
  successful automation check. Trigger evaluations that did not fire do not
  count as runs.

Exit codes are `0` for healthy or successful trace retrieval, `1` for observed
health failures, and `2` for incomplete inspection or command errors. A known
failure takes precedence over an unknown check, but every check keeps its own
status. Backups and physical device outcomes appear in `not_checked`; this
command alone is not an upgrade acceptance gate. The disabled HA backup
integration does not establish restic health, and an existing backup Repair is
still reported rather than silently ignored.

Trace output includes run IDs, timestamps, step paths, condition results, and
parent context IDs. It omits configuration, variables, service payloads, user
IDs, and free-form error text. Use HA's trace UI for those sensitive details.
Nix-declared automations default to 20 stored traces. The bedtime, morning, and
climate scripts also retain 20. Explicit automation trace settings take
precedence. Retention is count-based, not a guarantee of 24-hour coverage, and
HA saves traces on graceful shutdown rather than continuously to durable storage.

Before deployment, run the source with `uv run --script
modules/services/hass/hass-health.py` followed by the same subcommands. Supply
`--expected-version` and `--entity` on source health runs because the Nix wrapper
provides those defaults. Run the isolated CLI tests with
`uv run --with websockets==15.0.1 python modules/services/hass/_tests/test_hass_health.py`.
`hey check modules/services/hass` also runs them through Nix.

## Continuous runtime monitoring

NUC enables `hass-health.timer`, which runs the same read-only health check every
two minutes. It waits twelve minutes after host boot for integration startup
retries. No automatic restart, configuration write, or Repair dismissal occurs.
The monitor checks HA connectivity/authentication, the running version, every
enabled integration, five critical entities, and retained automation/script errors.
Timeouts and incomplete inspection also fail the check.

Gatus probes `Home Assistant Runtime` once a minute. `hass-health.service` writes
only its completion time, success/failure, and systemd result to a local runtime
file, including failures caused by timeout or signal. `hass-health-http.service`
serves status and sample time on loopback port 8124, without an HA credential.
On `nuc-home`, the timer also requires `home-live`. Tailscale Serve publishes
only the status at `https://homeassistant.cinnamon-rooster.ts.net/runtime/health`.
With `home-moved` present, the original NUC relays that sample to Gatus without
resetting its age. Its separate read-only check uses the same service name for
deployment comparisons. Leave the original climate capture path fenced.
The first timer check starts the server after creating its runtime directory.
The server gets a read-only mount of that directory at `/run/hass-health-status`.
This avoids systemd's `/run/private` isolation for preserved dynamic-user runtime
directories without sharing the checker's user identity or credential directory.
Only a successful sample no more than five minutes old returns HTTP 200.
Failure, missing or unreadable data, a future timestamp, and stale data return 503.
An unhealthy or unknown result publishes a failure without failing `hass-health.service`,
so it cannot fail a NixOS switch. A timeout, signal or other exit code still fails the unit. A stopped timer therefore cannot leave a permanently green cached result.
Idle HTTP connections time out after five seconds. systemd restarts a crashed
HTTP reader after five seconds; it does not restart HA or rerun the checker.
Restarting the reader does not refresh the sample or hide a stale checker.
Before the first sample, including the twelve-minute boot allowance, the status
is unknown rather than healthy. HA reports and trace data stay in the journal;
the HA token stays in a systemd credential, never in process arguments or the
Nix store. This monitor sends no report to an external backend.

The approved GitHub deployment uses `nuc_shipping.py request --ha-monitor` to
validate Gatus availability and the HA credential before writing the root-owned
`/var/lib/hass-health/nuc-ha-runtime-gatus.ready` marker. The timer, check service,
and loopback server require this marker. Ordinary deployments skip an unarmed
monitor; leaving `ha_monitor` false does not create the marker. Approved rollout
explicitly starts the timer after activation. Read-only diagnostics
never arm, start, or restart anything. Gatus endpoint configuration alone does
not establish that the monitor is live.

The existing Gatus SQLite history retains 1,500 results and 1,500 events per
endpoint, enough for over 24 hours of this one-minute probe. This retention also
applies to the other existing Gatus endpoints. Agents read the local endpoint API
`/api/v1/endpoints/smart-home_home-assistant-runtime/statuses?pageSize=1500`
through the guarded workflow. It includes timestamped probe outcomes and
HEALTHY/UNHEALTHY transitions even with no alert provider. Telegram is disabled
on the NUC; this change enables no push notification route. The existing Gatus
dead-man's switch remains unchanged and covers Gatus/host availability, not HA
runtime state. No Healthchecks check, plan, or notification channel is modified.

The monitor's `expectedWarnings` exempts only the existing
`backup/automatic_backup_failed@2026-04-17T04:28:36.370422+00:00` warning from
alert failure. It remains in the report and in HA's Repairs UI. A new creation
date, another Repair, or an escalation to error still fails. Ordinary
`hass-health health` stays strict unless `--expected-warning DOMAIN/ISSUE_ID@CREATED`
is explicitly supplied. This exemption does not establish restic backup health.

`expectedOffline` accepts `DOMAIN` or `DOMAIN/ENTRY_ID`. The NUC and
`ha-diagnostics` allow the `brother` printer domain. The `nuc-home` monitor and
`ha-diagnostics` also allow Squirty and Xiaomi air purifier #2 by config entry ID.
To resume alerts, remove the corresponding selector from both
`hosts/nuc-home/household.nix` and `.github/workflows/deploy-nuc.yml`.
Entries stay in the report. Only `setup_retry` and `setup_in_progress` are
exempt. Other setup errors and retries by sibling devices still fail.

Deployments do not require a healthy monitor. The workflow records the failures
in the latest report before activation, then waits up to six minutes for a new
report that adds none. A failure that was already there is listed but does not
fail the run. With no recent report before activation, any failure fails it.

After authorized deployment, inspect `systemctl list-timers hass-health`,
`systemctl status hass-health.service`, and `journalctl -u hass-health.service`.
Verify fresh successful Gatus probes and an active loopback server too. Stopping
or starting the timer or server changes live monitoring. Those actions are not
read-only diagnostics.

The deployment waits 280 seconds for automatic timer runs, then verifies an
active timer/server, two recent successful probes, and at least two local HA
reports and completion samples. `operation=ha-monitor-diagnostics` is read-only.
It returns Gatus outcomes/events, local report counts, failure categories, and
probe/report correlation counts, never HA report contents. It identifies timeout
or signal failures separately from HA failures. A failed probe matching a healthy
report is a possible false alarm; a successful probe matching an unhealthy report
is a possible false negative. Missing samples or reports are coverage gaps, not
proof of either. Failed completion samples never seen by Gatus are counted too;
a just-completed check may not have been probed yet.

For an active incident, `operation=ha-diagnostics` also reads each loopback
health route separately: Gatus on 8084, the HA monitor on 8124 and the email
receiver on 8126. It exports labelled HTTP statuses and allowlisted health
fields, service start/restart metadata, the Gatus listener PID and executable,
and categorized retained journals bounded to the preceding two hours. Raw
messages and unexpected response bodies stay on the host. The live integration
report identifies unloaded entries and known failure-reason codes without
exporting titles, addresses or raw reasons. This operation does not retry or
reload entries. It uses the existing HA runtime credential only on the host.

With explicit approval to retry one failed HomeKit entry, use the separate
`operation=ha-homekit-retry` and `homekit_entry_id`. The helper identifies only
that entry's device manufacturer/model and entity IDs, refuses other domains,
disabled entries and loaded entries, and issues one supported config-entry
reload. It never restarts HA or replays an uncertain POST. The workflow compares
HA PID/start before and after, then lets existing monitor samples run before
reading health again. The diagnostic journal also categorizes systemd lifecycle,
upgrade and OOM events. No raw message, name, address or pairing data leaves NUC.
NixOS's HA reload sends SIGHUP, which HA handles as a full restart; it is not an
acceptable substitute for this single-entry retry.

An unhealthy HA report can make the workflow fail even when diagnostic capture
succeeded; inspect its separate JSON reports rather than treating workflow
success as the health result.

Diagnostics also report `probe_coverage`: the requested interval, probe count,
leading/trailing gaps and internal gaps over 90 seconds. `complete` means the
one-minute probes cover that interval within this allowance, not continuous
observation or guaranteed journal retention. A fresh healthy endpoint can coexist
with truncated or gapped history. `journal.first_observed_at` identifies the
first retained report in the requested window; counts alone do not prove that
every report was retained. Notification configuration and delivery are not
inspected by this command.

Assess the first 24 hours after verified activation with read-only two-hour
samples and a final 24-hour history inspection. Compare transitions and missing
coverage against HA evidence, not just green probes. Startup unknowns and
truncated history must be reported separately. Physical device outcomes and
restic backup freshness remain outside this monitor's coverage.

Stop the bounded follow-up after the final assessment; this does not stop the
persistent NUC timer. No monitoring follow-up authorizes automatic repairs.

### Long-term operating contract

Keep steady-state monitoring in the existing systemd timer and local Gatus
probe. The bounded agent assessment is acceptance evidence, not a recurring
production dependency. SQLite retains probe outcomes across Gatus restarts,
while the runtime sample deliberately disappears on host reboot so old success
cannot survive a missing new checker run. Preserve the twelve-minute boot grace,
90-second checker timeout and atomic completion publication, including timeout
and signal failures. A checker that stops publishing turns unhealthy after its
five-minute freshness limit and the next Gatus probe, about six minutes after
the last successful sample at the nominal probe cadence.

Keep the bounded 1,500-result/event history rather than adding an unbounded
incident database or collecting all device attributes. At one probe per minute,
results cover about 25 hours, not a week. Journal eviction, outages and sampling
can still lose diagnostic evidence; use the bounded recurrence procedure below
promptly when attribution is needed. Do not duplicate its reader in a new agent
poller or silently expand global history limits.

Record every failure and recovery in Gatus. Keep notification debounce separate
from those raw outcomes: the existing optional Telegram provider requires three
failed probes, then two successful probes for a resolved notification. These
thresholds do not suppress failed history or automatically repair HA. Retained
trace errors can keep the check unhealthy until its trace window clears; do not
silently exempt them to make recovery look faster.

Recording is not delivered alerting. The NUC currently disables Telegram; the
external Gatus dead-man's switch checks Gatus/host availability, not HA runtime
health. Enabling a notification destination and testing a delivered failure and
resolved message require separate approval. That acceptance must distinguish
the current HA endpoint from the host dead-man's switch and account for expected
boot/maintenance downtime. No notification provider, credentials, extra check or
paid plan is enabled by this monitoring code.

## Climate recurrence diagnostics

### Automatic checker-triggered snapshots

When runtime monitoring is armed, `hass-health` atomically writes only the fixed
`climate.master_suite` availability and check time to its runtime directory.
`hass-climate-capture.path` starts a separate credential-isolated oneshot. Capture
latency, timeout and failure do not change the health result or delay publication
to Gatus. The existing two-minute checker cadence and Gatus/email policy remain
unchanged. This observes checker samples, not every HA state transition.

The reader reserves at most three attempts while unavailable and one on sampled
recovery per incident. Unknown/missing samples do not declare recovery. Duplicate,
future or older-than-180-second requests cannot trigger another HA read. Attempts
are consumed before I/O, including failed or killed reads. A new incident begins
only after an observed recovery. Sanitized snapshots go to the service journal;
`/var/lib/hass-climate-capture/latest.json` and `incident.json` retain the latest
snapshot and deduplication state with mode 0600 under a private state directory.
No retention cleanup or deletion is added. The unit has a 75-second deadline and
permits IP traffic only to loopback, never to the thermostat or a router.

The desired discriminating evidence is cached shared HomeKit connection
availability and relevant characteristic status codes, without values, names,
identifiers, pairing material or addresses. The packaged HA patch adds these
fields to existing authenticated device diagnostics only for
`climate.master_suite` and `climate.main_floor`. It checks the registry's device
and config-entry linkage and the live entity's HomeKit connection, then reads
the same cached characteristic inputs as `HomeKitEntity.available`. It performs
no device poll or settings change. Automatic triggering remains limited to
`climate.master_suite`; the existing explicit `--entity` read can inspect either.

Stock HA 2026.11.0 omits these fields. Until the patched package is activated and
HA restarted, snapshots still mark this evidence **unknown** and the capture
**partial**. Entity unavailability is never substituted for connection failure.
Publication alone does not load the patch. A full NUC deploy restarts HA when
needed. Do not restart it during a read-only investigation.

Each capture inventories only allowlisted configured HA router/controller domains,
active local controller/DHCP service names, and whether a default route exists.
`--network-sources` performs that same inventory alone, without historical journals.
No credentials, addresses, leases or unrelated entity data are exported. A default
gateway is not an authenticated client-event source. AP/DHCP events remain
uncollected until a read-only controller source and thermostat association are
verified; no LAN scan or active thermostat probe is used to discover one.

To preserve a continuous observation window, opt into the `preserve_ha` workflow
input or `nuc_shipping.py request --preserve-ha`. The guard builds the exact
target under the normal host lock, compares
HA unit/drop-in and activation membership against the actual live generation,
checks the dry activation for HA/dependency interruption, rechecks current main,
and verifies the same HA PID/start afterward. A changed HA closure is refused,
not hidden by disabling restarts. Publication alone is not installation proof.

### Bounded historical reads

When a user reports `climate.master_suite` unavailable or existing checker
evidence identifies that entity, use the published `ha-climate-recurrence`
operation in `.github/workflows/deploy-nuc.yml`. Agents prepare the inputs and
capture scope; the user does not need to paste a request template or calculate
UTC timestamps. An aggregate monitor failure alone does not identify this entity.

1. Establish the incident start from the user's observation or an existing
   timestamped checker report. Convert America/Chicago observations to UTC,
   resolving an ambiguous daylight-saving time before dispatch. Do not invent
   the start time from the time the agent began investigating.
2. Check the current capture authority and existing receipt before submitting
   anything. An authorized single capture means one workflow run, not a retry
   loop or an ongoing watcher. If authority or the incident start is missing,
   ask only for that missing decision or fact, not a prescribed approval message.
   A recovery comparison requires its own authorized capture allowance.
3. Verify authoritative current main, latest exact-main CI success, the approved
   diagnostic source and absence of a competing shared-workflow request. Record
   a fresh claim before dispatch. Set `expected_sha` to that exact main SHA,
   `operation=ha-climate-recurrence`, `incident_start` to the established UTC
   timestamp and `incident_cutoff` to the current UTC time recorded immediately
   before dispatch. Supply `recovered_at` only for an evidenced recovery within
   those bounds. Keep `ha_monitor`, `orb_pilot`, `recover_orb_pilot` and
   `restart_bluetooth` false. Do not deploy or publish new code to bypass a guard.
4. The reader includes a five-minute lead-in and caps the entire journal window
   at 30 minutes, leaving at most 25 minutes after the supplied incident start.
   Recovery includes up to five minutes afterward only within the cutoff and
   cap. Report truncation rather than shifting the incident start. The current
   entity state and mapping are execution-time snapshots; a queued read after
   recovery does not establish the state during the failure.
5. Reconcile the unique actor, dispatch time, operation title, captured SHA and
   run identity; follow completion through the existing event subscription path.
   Never blindly retry an ambiguous dispatch. Inspect the latest attempt and
   logs before reporting results, distinguishing diagnostic source from actual
   deployed revision and verifying mutation steps were skipped.
6. Report UTC and America/Chicago bounds, state/mapping, categorized errors,
   checker timing, retention/decoding omissions and the run link. Entity-specific,
   integration-wide and `aiohomekit` library evidence have separate attribution
   scopes. Zero matches do not prove absence of errors; separately stored
   traceback records may remain unassociated. The recurrence snapshot also
   follows the fixed entity's registry device ID to HA's device-scoped HomeKit
   diagnostics GET. Export only reported manufacturer, model, firmware, hardware
   version, HA version and an allowlisted transport type. Missing linkage,
   denied access or unsupported diagnostics preserve the other evidence, mark
   device metadata unknown and exit 2. Do not infer IP transport from missing
   metadata or equate reported hardware metadata with physical verification.
   Historical no-argument reads do not request device diagnostics. Keep the raw
   diagnostic response, entity map, other states, pairing data, identifiers,
   logs, addresses, attributes and credentials on-host. Passive endpoint metadata
   remains disabled while entity-to-endpoint association is unproved.

This procedure grants no standing execution authority or new automation. It
changes no live logging or settings and permits no restart, reload, active
network probe, reconnect, packet capture or automatic remediation. Preserve
Backup Repair, the persistent monitor, running work and disks. Do not reopen or
rescore a completed assessment. If a guard or access check fails, report the
specific blocker and leave the capture claim intact rather than bypassing it.

## FitBark

[FitBark](https://github.com/saubury/ha-fitbark) is Nix-managed. Do not install
a second copy through HACS. After an authorized deployment:

1. Register an application at the [FitBark developer portal](https://www.fitbark.com/dev/)
   to obtain a client ID and client secret.
2. Open **Settings → Devices & services → Add integration → FitBark** in Home
   Assistant, enter the application credentials, and complete the OAuth login.
3. Confirm each dog appears as a device. The integration initially imports
   42 days of activity into recorder statistics.

Keep credentials in Home Assistant's config flow, never in Nix or YAML. The
integration attempts to register `https://my.home-assistant.io/redirect/oauth`
with FitBark automatically. If registration fails, register that redirect with
FitBark before retrying OAuth. The existing `default_config` supplies the required
`application_credentials` and `recorder` integrations.

## Jev (TypeSafe)

[HA-Jev](https://github.com/AboveColin/HA-Jev) and its `jevclient` dependency are
Nix-managed. It requires Home Assistant 2026.9 or newer, supplied by the separate
`nixpkgs-hass` input without upgrading the rest of the host.

After an authorized deployment, go to **Settings → Devices & services → Add
integration → Jev (TypeSafe)** and enter a [TypeSafe](https://typesafe.ai) API key.
Keep the key in the integration's config entry, not in Nix or YAML. Do not install
a second copy through HACS.

The `jev.noul`, `jev.choice`, `jev.score`, and `jev.ask` actions then become
available. No question contexts, polling, or automations are enabled here yet.
Selected state is sent to TypeSafe's cloud API, and requests (including setup
validation) are billable. Set a daily input-token budget in the integration
options before enabling recurring questions. Persistent question contexts belong
in Nix-managed `services.home-assistant.config.jev`; choose real entities and a
specific use case before adding them. Do not use model decisions for
safety-critical controls.

## Backups

HA state lives in `/var/lib/hass` and is backed up nightly by restic (see `hosts/nuc/backups.nix`).

### What's Backed Up

| Data                                           | Location                                                           | Recoverable from Nix?                                                              |
| ---------------------------------------------- | ------------------------------------------------------------------ | ---------------------------------------------------------------------------------- |
| Device pairings (Zigbee, BLE, Matter, HomeKit) | `/var/lib/hass/.storage/`                                          | ❌ No — must restore from backup                                                   |
| Integration configs (API keys, tokens)         | `/var/lib/hass/.storage/`                                          | ❌ No                                                                              |
| Entity/device registry (names, areas, IDs)     | `/var/lib/hass/.storage/core.*_registry`                           | No; restore from backup, preserving identities and assignments                     |
| Automations (UI-created)                       | `/var/lib/hass/automations.yaml`                                   | ❌ No                                                                              |
| Declarative automations                        | Family Ops `infra/home-assistant/config/_domains/`                 | Family Ops Alchemy owns the release                                                |
| HA config (recorder, helpers)                  | Family Ops `infra/home-assistant/`                                 | Family Ops Alchemy owns the release                                                |
| HTTP config (port, trusted proxies)            | `/var/lib/hass/.storage/http`                                      | ❌ No — manage under Settings > System > Network; restore from backup              |
| Extra components (ecobee, cast, etc.)          | `default.nix`                                                      | ✅ Yes — rebuilt from Nix                                                          |
| Recorder history (energy, temps, states)       | PostgreSQL (`hass` db), dumped to `/var/backup/hass/recorder.dump` | ❌ No — restore the nightly restic dump                                            |
| Marketplace integrations                       | `/var/lib/hass/custom_components/`                                 | Partial — Marketplace is built in; downloaded integrations may need reinstallation |
| Declarative blueprints and dashboard           | Family Ops `infra/home-assistant/config/`                          | Family Ops Alchemy owns the release                                                |
| UI-created Lovelace dashboards                 | `/var/lib/hass/.storage/lovelace*`                                 | No; restore from backup                                                            |
| Alchemy custody and immutable releases         | `/var/lib/family-ops-home-assistant`                               | No; restore durable state from backup                                              |

### Backup Schedule

- **Frequency:** Daily at midnight
- **Retention:** 7 daily, 5 weekly, 12 monthly
- **Monitoring:** [Healthchecks.io](https://healthchecks.io) ping on start/finish
- **Excludes:** `.stversions`, `.git`

### Recovery Procedure

1. Restore a selected restic snapshot into a disposable staging directory and
   verify `/var/lib/hass`, `/var/lib/family-ops-home-assistant` and the recorder
   archive before changing the running system.
2. With explicit recovery authority and downtime, restore HA state and its
   matching Alchemy custody together. Preserve config-entry, entity, device and
   area identities, UI includes and canonical release links. Never overwrite a
   running registry or substitute new Alchemy state.
3. Recover PostgreSQL as described below, then verify startup admission, runtime
   health and identity preservation through protected CI. Rebuilding NixOS
   restores the native runtime; it does not recreate the Alchemy handoff or YAML.

### What Can't Be Recovered

If backups are lost AND HA storage is gone, you'd need to:

- Re-pair all Zigbee/BLE/Matter/HomeKit devices manually
- Re-authenticate all cloud integrations (ecobee, Spotify, etc.)
- Recreate Lovelace dashboards
- Re-download HACS community integrations

Nix rebuilds the native runtime and components. Family Ops retains declarative
helpers, scenes, scripts, blueprints and automations; its durable custody must
also be recovered before startup.

### PostgreSQL recorder backup

The recorder database lives in PostgreSQL, **not** in `/var/lib/hass`. Before each
daily restic backup, `pg_dump --format=custom` takes a consistent online snapshot
using the configured PostgreSQL package and database name. HA stays running.
The root-only dump at `/var/backup/hass/recorder.dump` is replaced atomically only
after the dump succeeds, then included in the same restic snapshot as HA state.
A dump failure aborts the backup instead of reporting success with yesterday's
dump. The dump inherits the daily backup's R2 destination and retention.

For recovery, restore `/var/backup/hass/recorder.dump` from the chosen restic
snapshot into a staging directory. With separately authorized downtime, stop HA
and use the matching PostgreSQL `pg_restore` to load it into an empty `hass`
database owned by the configured HA database user, then restart HA. Do not restore
over a running recorder or overwrite an existing database without a recovery plan.

This backs up retained history and statistics; it does not extend HA's recorder
retention or recover history already purged before the snapshot.

### Native backup integration is intentionally disabled

HA's built-in backup integration (`backup` domain) is disabled at the config-entry level (`disabled_by: "user"` in `.storage/core.config_entries`). On a native NixOS install (not HAOS), the integration has no backup agent (no Supervisor, no configured network share), so every automatic backup attempt fails with `backup_manager_error` and generates a persistent "Automatic backup could not be created" warning.

The backup integration auto-creates its config entry on every HA startup via `discovery_flow.async_create_flow` in `backup/__init__.py`, so deleting the entry is not durable — it returns on restart. Disabling it (not deleting) persists across restarts.

Restic covers `/var/lib/hass` nightly (see schedule above). The native backup integration adds no value here and is intentionally left disabled.

## Declarative Device Management

Family Ops retains `devices.yaml` as the declarative area and room-icon source.
The migration preserves the existing registry without reapplying it. The former
`apply-devices.py` and `hass-apply-devices.service` are retired; device assignment
changes require a separately approved registry migration through the new owner.

### Shared electrical supply: Dishwasher and Trashcan

Edmund confirmed on 2026-11-05 that these Nanoleaf Essentials bulbs share one
physical power switch:

| Bulb       | Light entity               | Matter node |
| ---------- | -------------------------- | ----------- |
| Dishwasher | `light.kitchen_dishwasher` | 30          |
| Trashcan   | `light.kitchen_trashcan`   | 29          |

Switching this supply power-cycles both bulbs. Dishwasher-only electrical
recovery is not possible with this switch. Approval to recover Dishwasher alone
does not authorize a shared-switch cycle; that requires approval covering both
bulbs. A Matter light off/on command does not interrupt the electrical supply.

## Module Options

```nix
modules.services.hass = {
  enable = true;
  extraComponents = [ "spotify" "cast" ];  # Additional HA integrations
  postgres.enable = true;                   # PostgreSQL recorder backend
  matter.enable = true;                     # Matter/Thread support
  homebridge.enable = true;                 # Homebridge for HomeKit
  tailscaleService.enable = true;           # HTTPS via Tailscale
};
```
