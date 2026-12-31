# Disk monitoring

Run `hey disks` from the checkout. `nuc-home` reads the report locally. Other
hosts use noninteractive SSH to `emiller@nuc-home`. On `nuc-compute` the
`disk-fleet-hub` alias pins the LAN destination and host key. Its dedicated
`~/.ssh/disk-fleet` key only allows reading the report from compute's address.
The command never runs sudo or sends its arguments
to the remote shell. Use `hey disks --unhealthy --json` for triage,
`hey disks unas --since 7d` for history and `hey disks explain SERIAL` for the
host's filesystem, backup job and SMART evidence. Exit codes: 0 for no actionable
issues (including advisories), 1 for issues, 2 for unavailable or stale reports
and usage errors.

## Check cooling

`hey disks unas --thermal` shows fan RPM, peak temperatures and estimated hours
at or above 50°C and 55°C. Add `--since 1d` to narrow the default seven days.
JSON and `explain` include hourly sampled maxima keyed by UTC hour. Jev receives
the summary, not the hourly series. HDD readings of 55°C or more appear in
`--unhealthy` as airflow advisories without changing alerts or exit codes.

The NUC retains distinct SMART samples in `/var/lib/disk-fleet/temperatures.json`
starting at activation. No extra disk reads are requested. Each reading accounts
for half the interval to its neighbor. Gaps over 75 minutes for HDDs or 25 for
SSDs don't count. One reading has no duration. Mirror deltas compare fresh
same-model bulk drives sampled within five minutes; positive means warmer.

UNAS reads the NCT6798 tachometers through `nct6775`. Firmware controls speed.
Channel numbers don't identify physical fans. Zero can mean an unused header;
missing telemetry is distinct from a stopped fan.

## Ask Jev what to investigate

Use the `review_disks` Amp tool on the NUC, or `hey disks --jev unas --since 7d --json`
with Node 24.2+ and `TYPESAFE_API_KEY`. Omit the host for the fleet. The Amp tool
uses Amp credentials and the same seven-day default. Each review sends one Jev
request with host names, drive roles, models, temperatures, SMART readings and
recent error counts. Serial numbers, raw journals and thread text stay local.

For a weekly review, compare the findings with the previous report and check
`hey disks explain SERIAL` before recommending action. `--since` includes up to
seven rolling 24-hour buckets of kernel disk errors and smartd warnings per host,
newest first. Counts measure journal entries. One incident can produce several.
Each collection rereads the local journal across boots and omits days before
the earliest retained entry. A partial
bucket means the journal starts later or the scan hit its 20,000-entry limit
per source. Missing history is unavailable, not a zero count. Journal retention
doesn't prove continuous uptime. Only the separate ten-minute counts affect
log alerts. They overlap the newest bucket, so don't add them to the totals.
Jev can suggest cooling checks (including HDDs at 55°C or above), media checks,
link checks when CRC counts rise, or missing coverage. Its labels never change
health, exit status or alerts. A failed review exits 2; plain `hey disks` stays
available without Jev. Run `node --test hosts/shared/disk-health/review.test.mjs`
for offline review checks.

## Interpret the evidence

The host checks kernel errors, smartd and mounted filesystems every five minutes.
Scrutiny samples SSDs every 15 minutes and UNAS HDDs hourly. The collector skips
sleeping HDDs. A disk without recent samples is unobserved, even if asleep.
Evidence expires after 12 minutes, SSD samples after 35 and HDD samples after 75.
The dashboard on the NUC listens at `http://127.0.0.1:18080`. Keep the full API
private. LAN port 18381 accepts uploads from listed host addresses only. It relies
on a trusted LAN, without encryption or cryptographic client authentication.

Use `collector_date` for freshness. History dates mark Scrutiny aggregation
windows, not individual reads. Counter deltas compare the newest two available
windows. A null delta means there is no baseline. Scrutiny's statistical grade
alone is advisory. Check the raw attribute, whether it changed, and kernel and
filesystem errors before diagnosing a failure. On UNAS use `smartctl -n standby
-a`, not `-x`: reading extended log 0x0c timed out on the legacy WD60EFAX.
Backup timestamps show successful systemd jobs, not proof of recoverability.

## Rollout

1. Deploy the `nuc-home` hub before the collectors. Keep `/var/lib/scrutiny` together
   with `/var/lib/influxdb2` during recovery. Scrutiny generates the initial
   database credentials on the host. No default password is needed.
2. The standalone spares use `/persist/ssh_host_ed25519_key` for agenix.
   The hub expects the serials
   in `inventory.json` for hosts listed in `hosts/home-network.json`. Update
   that inventory after confirming a replacement by serial and role.
3. Family Ops provisions `<host>/disk-health` in the Gatus Healthchecks.io
   project (five minutes, ten minutes of grace). Keep the management key there.
   Place each encrypted file under `hosts/shared/disk-health/heartbeats/<host>/disk-health-ping-url.age`
   and track it in Git before building. Agenix supplies the root-only file at
   `/run/agenix/disk-health-ping-url`. Without it the local health endpoint
   still works but no external heartbeat is sent. `nuc-lab` uses the existing
   `nuc/disk-health` check with its URL re-encrypted for the rebuilt host.
   `nuc-home` and `nuc-compute` retain `nuc-spare-1` and `nuc-spare-2`
   respectively. `nuc-home` reports fleet health;
   other hosts report local evidence and collector completion. Check each last
   ping independently. `heartbeat_configured` indicates file presence only.
4. Verify `systemctl list-timers 'disk-*' 'scrutiny-*'`, `journalctl -u smartd`,
   `curl -fsS http://127.0.0.1:18381/health` on the NUC, and `hey disks --json`.
   Confirm every expected serial has a fresh sample before trusting the dashboard.

Run `python3 -B -m unittest discover -s hosts/shared/disk-health` to replay the
failure, counter, missing disk and stale sample scenarios without touching disks.
