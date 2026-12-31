"""Read only the published snapshot. No user arguments cross the SSH boundary."""

import argparse
import json
import socket
import subprocess
import time
from datetime import datetime
from itertools import pairwise
from pathlib import Path


def summarize_temperatures(disks, cutoff, now):
    mirrors = []
    for disk in disks:
        samples = [(t, c) for t, c in disk.pop("temperature_samples", []) if t >= cutoff]
        if not samples:
            disk["thermal"] = None
            continue
        peaks = {}
        for stamp, temp in samples:
            hour = time.strftime("%Y-%m-%dT%H:00Z", time.gmtime(stamp))
            peaks[hour] = max(temp, peaks.get(hour, temp))
        # Split an interval equally between its endpoints. Never bridge a missed poll.
        max_gap = 4500 if disk.get("rotational") else 1500
        covered = hot = high = 0
        for (start, a), (end, b) in pairwise(samples):
            elapsed = end - start
            if 0 < elapsed <= max_gap:
                covered += elapsed
                hot += elapsed * ((a >= 50) + (b >= 50)) / 2
                high += elapsed * ((a >= 55) + (b >= 55)) / 2
        disk["thermal"] = dict(
            peak_c=max(peaks.values()),
            hourly_peaks_c=peaks,
            samples=len(samples),
            observed_hours=round(covered / 3600, 2),
            hours_at_least_50c=round(hot / 3600, 2) if covered else None,
            hours_at_least_55c=round(high / 3600, 2) if covered else None,
        )
        if disk["role"] == "bulk mirror" and now - samples[-1][0] <= max_gap:
            mirrors.append((disk, *samples[-1]))
    if len(mirrors) == 2:
        (left, t1, a), (right, t2, b) = mirrors
        if left.get("model") and left["model"] == right.get("model") and abs(t1 - t2) <= 300:
            left["thermal"]["mirror_delta_c"] = a - b
            right["thermal"]["mirror_delta_c"] = b - a


def main():
    parser = argparse.ArgumentParser(
        prog="hey disks",
        description=__doc__,
        epilog="Use hey disks --jev [HOST] [--since 7d] [--json] for an opt-in TypeSafe review.",
    )
    parser.add_argument("target", nargs="?", help="host name or 'explain'")
    parser.add_argument("serial", nargs="?", help="disk serial for explain")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--thermal", action="store_true", help="show sampled peaks and hot hours (up to 7d)")
    parser.add_argument("--unhealthy", action="store_true", help="include advisories and monitoring gaps")
    parser.add_argument("--since", "--history", metavar="Nd", help="show available daily samples, 1d to 30d")
    args = parser.parse_args()
    if (args.target == "explain") != bool(args.serial):
        parser.error("use hey disks explain SERIAL")
    if args.since and args.since not in {f"{n}d" for n in range(1, 31)}:
        parser.error("expected 1d through 30d")
    now = time.time()
    cutoff = now - int(args.since[:-1]) * 86400 if args.since else None
    path = Path("/run/disk-fleet/report.json")
    host = socket.gethostname()
    try:
        if host == "nuc-home":
            raw = path.read_bytes()
        else:
            raw = subprocess.check_output(
                [
                    "ssh",
                    "-oBatchMode=yes",
                    "-oIdentityAgent=none",
                    "-oStrictHostKeyChecking=yes",
                    "-oClearAllForwardings=yes",
                    "-oIdentitiesOnly=yes",
                    "emiller@disk-fleet-hub" if host == "nuc-compute" else "emiller@nuc-home",
                    "cat",
                    str(path),
                ],
                timeout=15,
            )
        report = json.loads(raw)
        if not -60 <= now - report["timestamp"] <= 720:
            raise ValueError("stale fleet report or clock skew")
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as exc:
        parser.exit(2, f"disk monitoring unavailable: {exc}\n")

    if args.serial:
        if not any(d["serial"] == args.serial for h in report["hosts"].values() for d in h["disks"]):
            parser.error("unknown disk serial")
    elif args.target and args.target not in report["hosts"]:
        parser.error("unknown host")
    selected = {}
    for host, evidence in report["hosts"].items():
        if args.target and not args.serial and args.target != host:
            continue
        summarize_temperatures(evidence["disks"], max(cutoff or 0, now - 7 * 86400), now)
        disks = []
        for disk in evidence["disks"]:
            if args.serial and disk["serial"] != args.serial:
                continue
            if disk.get("rotational") and (disk.get("temp") or 0) >= 55:
                disk["cooling_advisory"] = "HDD at or above 55°C: check airflow"
            if args.unhealthy and not (
                disk["issues"] or disk.get("advisory") or disk.get("cooling_advisory") or evidence["issues"]
            ):
                continue
            if cutoff and "history" in disk:
                disk["history"] = [
                    row
                    for row in disk["history"]
                    if datetime.fromisoformat(row["date"]).timestamp() >= cutoff
                ]
            disks.append(disk)
        if disks or (not args.serial and evidence["issues"]):
            selected[host] = dict(evidence, disks=disks)
            if args.since and evidence.get("log_history"):
                selected[host]["log_history"] = evidence["log_history"][: int(args.since[:-1])]
    report["hosts"] = selected
    report["healthy"] = not any(
        h["issues"] or any(d["issues"] for d in h["disks"]) for h in selected.values()
    )
    if args.json or args.serial:
        print(json.dumps(report, indent=None if args.json else 2))
    else:
        for host, evidence in selected.items():
            print(host, *evidence["issues"], sep=": ")
            for mount, fs in evidence.get("filesystems", {}).items():
                if fs.get("scrub", {}).get("state") == "pending":
                    print(f"  {mount}: first scrub pending")
            if host == "unas":
                fans = evidence.get("fan_rpm") or {}
                print("  fan RPM:", "  ".join(f"{name}={rpm}" for name, rpm in fans.items()) or "unavailable")
            if cutoff and not args.thermal:
                logs = evidence.get("log_history")
                if not logs:
                    print("  journal history unavailable")
                for row in logs or []:
                    start = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(row["start"]))
                    print(
                        f"  24h from {start}: kernel disk error entries: {row['kernel_disk_errors']}, "
                        f"smartd warning entries: {row['smartd_warnings']}" + (" (partial)" if row["partial"] else "")
                    )
            for disk in evidence["disks"]:
                notices = [*disk["issues"], disk.get("advisory"), disk.get("cooling_advisory")]
                state = "; ".join(filter(None, notices)) or "OK"
                print(f"  {disk['serial']:<18} {disk['role']:<15} {disk.get('temp', '?')}°C  {state}")
                if args.thermal:
                    stats = disk["thermal"]
                    if not stats:
                        print("    thermal history unavailable")
                        continue
                    detail = f"peak {stats['peak_c']}°C · {stats['samples']} samples"
                    if stats["observed_hours"]:
                        detail += (
                            f" · ~{stats['hours_at_least_50c']}h ≥50°C · ~{stats['hours_at_least_55c']}h ≥55°C"
                            f" over {stats['observed_hours']}h observed"
                        )
                    else:
                        detail += " · duration unknown"
                    if "mirror_delta_c" in stats:
                        detail += f" · {stats['mirror_delta_c']:+d}°C vs mirror"
                    print("   ", detail)
                elif cutoff:
                    for row in disk.get("history", []):
                        print("   ", json.dumps(row))
    return 0 if report["healthy"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
