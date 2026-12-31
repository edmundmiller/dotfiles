"""Collect local disk evidence without forwarding journal entries or command stderr."""

import json
import os
import re
import socket
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path


DISK_ERROR = re.compile(
    r"\bsd \d+:\d+:\d+:\d+: attempting task abort|"
    r"\b(?:I/O error|blk_update_request|medium error|uncorrectable error)\b|"
    r"\b(?:nvme\d+|ata\d+|sd[a-z]+|btrfs|zfs|zio)\b.*"
    r"(?:error|failed|timeout|timed out|resetting|corrupt|csum failed|read.only)",
    re.I,
)


def command(*args, allowed=(0,)):
    result = subprocess.run(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=10,
        env={**os.environ, "LC_ALL": "C"},
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode not in allowed:
        result.check_returncode()
    return result.stdout.strip()


@contextmanager
def probe(issues, label):
    try:
        yield
    except subprocess.CalledProcessError as exc:
        issues.append(f"{label}: {exc.cmd[0]} exited {exc.returncode}")
    except (OSError, subprocess.TimeoutExpired, ValueError, TypeError, KeyError, AttributeError) as exc:
        issues.append(f"{label}: {type(exc).__name__}")


def collect_zfs(fs, issues):
    data = command("zpool", "status", "-jp", "--json-flat-vdevs", "zroot")
    pool = json.loads(data)["pools"]["zroot"]
    fs.update(pool="zroot", state=pool["state"], errors=int(pool["error_count"]), devices={})
    if fs["state"] != "ONLINE" or fs["errors"]:
        issues.append(f"zroot: {fs['state']}, {fs['errors']} data errors")
    for name, dev in pool["vdevs"].items():
        counters = {key: int(dev[key]) for key in ("read_errors", "write_errors", "checksum_errors")}
        fs["devices"][name] = dict(counters, state=dev["state"])
        if dev["state"] != "ONLINE" or any(counters.values()):
            issues.append(f"zroot {name}: {dev['state']}, {sum(counters.values())} device errors")
    scan = pool.get("scan_stats", {})
    state = scan.get("state", "NONE")
    errors = int(scan.get("errors", 0))
    fs["scan"] = dict(
        function=scan.get("function"), state=state, errors=errors, end_time=int(scan.get("end_time", 0))
    )
    if state not in ("FINISHED", "SCANNING") or errors:
        issues.append(f"zroot scan: {state}, {errors} errors")


def collect_btrfs(path, fs, issues):
    with probe(issues, f"{path} device stats"):
        stats = command("btrfs", "device", "stats", path)
        devices = fs["devices"] = {}
        for line in stats.splitlines():
            match = re.fullmatch(r"\[(.+)\]\.(\w+)\s+(\d+)", line)
            if not match:
                raise ValueError
            device, counter, value = match.groups()
            devices.setdefault(device, {})[counter] = int(value)
            if int(value):
                issues.append(f"{path} {device}: {counter}={value}")
        if not devices:
            raise ValueError
    with probe(issues, f"{path} scrub"):
        status = command("btrfs", "scrub", "status", path)
        fields = dict(re.findall(r"^(Status|Error summary):[ \t]*(.*)$", status, re.M))
        state = fields.get("Status", "unknown").strip().lower()
        summary = fields.get("Error summary", "").strip()
        if "Status" not in fields and summary == "no errors found" and re.search(r"^\s*no stats available\s*$", status, re.M):
            # Lab replaces its root subvolume at boot. Its persistent sibling dates the install.
            anchor = "/persist" if path == "/" and socket.gethostname() == "nuc-lab" else path
            created = int(command("stat", "-c", "%W", anchor))
            # Monthly timers have a one-day firing window, even after a 31-day month.
            if created > 0 and 0 <= time.time() - created < 32 * 86400:
                fs["scrub"] = dict(state="pending", error_free=None)
                return
            state = "no history"
            summary = ""
        fs["scrub"] = dict(state=state, error_free=summary == "no errors found" if summary else None)
        if state not in ("finished", "running"):
            issues.append(f"{path} scrub: {state}")
        elif summary != "no errors found" and (summary or state == "finished"):
            issues.append(f"{path} scrub: errors or missing summary")


def journal_history(now):
    """Count entries once in rolling 24-hour buckets, newest first, across boots."""
    journal = ("journalctl", "-q", "--no-pager", "-o", "json")
    oldest = command(*journal, "-n", "+1", "--output-fields=__REALTIME_TIMESTAMP")
    retained = int(json.loads(oldest)["__REALTIME_TIMESTAMP"]) // 1000000
    day = 86400
    rows = [dict(start=now - n * day, kernel_disk_errors=0, smartd_warnings=0) for n in range(1, 8)]
    # Bound memory during an error storm. A truncated scan only covers its retained tail.
    limit = 20000
    for key, filters in (
        ("kernel_disk_errors", ("_TRANSPORT=kernel", "--output-fields=MESSAGE")),
        ("smartd_warnings", ("-u", "smartd.service", "-p", "warning", "--output-fields=__REALTIME_TIMESTAMP")),
    ):
        records = command(
            *journal, f"--since=@{now - 7 * day}", f"--until=@{now}", "-n", str(limit), *filters
        ).splitlines()
        for i, line in enumerate(records):
            entry = json.loads(line)
            stamp = int(entry["__REALTIME_TIMESTAMP"]) // 1000000
            if i == 0 and len(records) == limit:
                retained = max(retained, stamp + 1)
            if not now - 7 * day <= stamp < now:
                continue
            if key == "kernel_disk_errors" and not DISK_ERROR.search(entry["MESSAGE"]):
                continue
            rows[(now - stamp - 1) // day][key] += 1
    for row in rows:
        row["partial"] = row["start"] < retained
    return [
        row
        for row in rows
        if row["start"] + day > retained or row["kernel_disk_errors"] or row["smartd_warnings"]
    ]


def collect_evidence():
    """Overlap five-minute invocations so timer jitter does not lose journal events."""
    host = socket.gethostname()
    issues = []
    filesystems = {}
    report = dict(
        host=os.getenv("DISK_COLLECTOR_ID", host),
        timestamp=int(time.time()),
        issues=issues,
        filesystems=filesystems,
        serials=[],
    )
    report["heartbeat_configured"] = os.path.isfile("/run/agenix/disk-health-ping-url")
    if host == "unas":
        report["fan_rpm"] = None
        with probe([], "fan telemetry"):
            for chip in Path("/sys/class/hwmon").glob("hwmon*"):
                if (chip / "name").read_text().strip() == "nct6798":
                    report["fan_rpm"] = {
                        path.name.removesuffix("_input"): int(path.read_text())
                        for path in sorted(chip.glob("fan[0-9]*_input"))
                    } or None
                    break
    with probe(issues, "disk serials"):
        disks = json.loads(command("lsblk", "-Jdn", "-o", "TYPE,SERIAL"))["blockdevices"]
        report["serials"] = sorted(
            d["serial"].strip() for d in disks if d["type"] == "disk" and (d["serial"] or "").strip()
        )
        if not report["serials"]:
            issues.append("lsblk: no disk serials")
    with probe(issues, "smartd"):
        state = command("systemctl", "is-active", "smartd.service", allowed=(0, 3, 4))
        report["smartd"] = state
        if state != "active":
            issues.append(f"smartd: {state or 'unknown'}")
    journal = ("journalctl", "-q", "--since=-10min", "-o", "cat", "--no-pager")
    with probe(issues, "kernel journal"):
        lines = command(*journal, "_TRANSPORT=kernel").splitlines()
        count = report["kernel_disk_errors"] = sum(bool(DISK_ERROR.search(line)) for line in lines)
        if count:
            issues.append(f"kernel: {count} disk errors in 10m")
    with probe(issues, "smartd journal"):
        warnings = command(*journal, "-u", "smartd.service", "-p", "warning")
        report["smartd_warnings"] = len(warnings.splitlines())
        if warnings:
            issues.append("smartd: warnings in 10m")
    # Systemd's unit-finished message survives reboot. It is not a restore test.
    backups = report["last_backup_job_success"] = {}
    for job in {"nuc": ["restic-backups-daily"], "unas": ["restic-backups-daily", "btrbk-unas"]}.get(
        host, []
    ):
        with probe(issues, job):
            record = command(
                "journalctl",
                "-q",
                "-n1",
                "-o",
                "json",
                f"UNIT={job}.service",
                "MESSAGE_ID=39f53479d3a045ac8e11786248231fbf",
            )
            backups[job] = int(json.loads(record)["__REALTIME_TIMESTAMP"]) // 1000000 if record else None
    expected = "zfs" if host == "nuc" else "btrfs"
    mounts = {
        "unas": ("/", "/data", "/preservation"),
        "nuc-home": ("/", "/srv/production"),
        "nuc-compute": ("/", "/var/lib/amp-orbs"),
        "nuc-lab": ("/", "/srv/workloads"),
    }.get(host, ("/",))
    for path in mounts:
        fs = filesystems[path] = {}
        with probe(issues, f"{path} mount"):
            kind = command("findmnt", "-rn", "-M", path, "-o", "FSTYPE", allowed=(0, 1))
            fs["type"] = kind or None
            if kind != expected:
                issues.append(f"{path}: expected {expected} mount, got {kind or 'missing'}")
            elif expected == "zfs":
                with probe(issues, "zroot status"):
                    collect_zfs(fs, issues)
            else:
                collect_btrfs(path, fs, issues)
    # History is advisory. A failed scan must not change the live heartbeat.
    report["log_history"] = None
    with probe([], "journal history"):
        report["log_history"] = journal_history(report["timestamp"])
    return report


if __name__ == "__main__":
    print(json.dumps(collect_evidence()))
