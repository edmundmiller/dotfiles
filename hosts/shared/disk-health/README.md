# Disk monitoring

Run `hey disks` from the checkout. Off the NUC this uses noninteractive SSH to
read one file as `emiller@nuc`. The command never runs sudo or sends its arguments
to the remote shell. Use `hey disks --unhealthy --json` for triage,
`hey disks unas --since 7d` for history and `hey disks explain SERIAL` for the
host's filesystem, backup job and SMART evidence. Exit codes: 0 for no actionable
issues (including advisories), 1 for issues, 2 for unavailable or stale reports
and usage errors.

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

1. Deploy the NUC hub and the UNAS collector. Keep `/var/lib/scrutiny` together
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
   still works but no external heartbeat is sent. The NUC defers the Gatus
   dashboard entry because deployment protects that unit. The NUC reports fleet health;
   other hosts report local evidence and collector completion. Check each last
   ping independently. `heartbeat_configured` indicates file presence only.
4. Verify `systemctl list-timers 'disk-*' 'scrutiny-*'`, `journalctl -u smartd`,
   `curl -fsS http://127.0.0.1:18381/health` on the NUC, and `hey disks --json`.
   Confirm every expected serial has a fresh sample before trusting the dashboard.

Run `python3 -B -m unittest discover -s hosts/shared/disk-health` to replay the
failure, counter, missing disk and stale sample scenarios without touching disks.
