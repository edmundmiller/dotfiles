"""Read only the published snapshot. No user arguments cross the SSH boundary."""

import argparse
import json
import socket
import subprocess
import time
from datetime import datetime
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(
        prog="hey disks",
        description=__doc__,
        epilog="Use hey disks --jev [HOST] [--since 7d] [--json] for an opt-in TypeSafe review.",
    )
    parser.add_argument("target", nargs="?", help="host name or 'explain'")
    parser.add_argument("serial", nargs="?", help="disk serial for explain")
    parser.add_argument("--json", action="store_true")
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
    try:
        if socket.gethostname() == "nuc":
            raw = path.read_bytes()
        else:
            raw = subprocess.check_output(
                [
                    "ssh",
                    "-oBatchMode=yes",
                    "-oIdentityAgent=none",
                    "-oStrictHostKeyChecking=yes",
                    "emiller@nuc",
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
        disks = []
        for disk in evidence["disks"]:
            if args.serial and disk["serial"] != args.serial:
                continue
            if args.unhealthy and not (disk["issues"] or disk.get("advisory") or evidence["issues"]):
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
            if cutoff:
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
                state = "; ".join(disk["issues"]) or disk.get("advisory", "OK")
                print(f"  {disk['serial']:<18} {disk['role']:<15} {disk.get('temp', '?')}°C  {state}")
                if cutoff:
                    for row in disk.get("history", []):
                        print("   ", json.dumps(row))
    return 0 if report["healthy"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
