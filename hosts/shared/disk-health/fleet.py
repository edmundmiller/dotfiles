"""Join Scrutiny's latest successful sample with local, independently timed evidence."""

import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.request import urlopen
from uuid import UUID


def api(path):
    with urlopen(f"http://127.0.0.1:18080/api/{path}", timeout=5) as response:
        result = json.load(response)
    if result["success"] is not True:
        raise ValueError("Scrutiny query failed")
    return result["data"]


def assess(disk, entry, history, now):
    device = entry["device"]
    smart = entry["smart"]
    stamp = datetime.fromisoformat(smart["collector_date"]).timestamp()
    status = device["device_status"]
    issues = disk["issues"]
    disk.update(
        model=device["model_name"],
        rotational=bool(device["rotational_speed"]),
        scrutiny_uuid=device["scrutiny_uuid"],
        smart_passed=not status & 1,
        scrutiny_failed=bool(status & 2),
        **smart,
    )
    if not -60 <= now - stamp <= (4500 if device["rotational_speed"] else 2100):
        issues.append("stale SMART sample or clock skew")
        # Historical readings remain in the series, never as a current airflow alert.
        disk.pop("temp", None)
    if status & 1:
        issues.append("SMART failed")
    if not history or not history[0]["attrs"]:
        issues.append("SMART attributes unavailable")
        return

    # Details are daily last-value buckets, not collector timestamps.
    attrs = history[0]["attrs"]
    disk["attributes"] = {
        key: a
        for key, a in attrs.items()
        if a["status"] & 7 or key in ("170", "231", "percentage_used", "available_spare", "critical_warning")
    }
    for key, attr in attrs.items():
        if attr.get("when_failed") == "now" or attr["status"] & 1:
            issues.append(f"attribute {key} failing now")
    if attrs.get("critical_warning", {}).get("value"):
        issues.append("NVMe critical warning")
    flagged = [key for key, attr in attrs.items() if attr["status"] & 6]
    if status & 2 or flagged:
        grade = "threshold failed" if status & 2 else "warning"
        disk["advisory"] = f"Scrutiny {grade}: {', '.join(flagged) or 'inspect history'}"
    if attrs.get("percentage_used", {}).get("value", 0) >= 90:
        issues.append("NVMe endurance at least 90% used")
    if attrs.get("231", {}).get("raw_value", 100) <= 10 and device["model_name"] == "SATA SSD":
        issues.append("SATA SSD life at most 10% remaining")

    disk["history"] = []
    for point in history:
        counters = {}
        for key, name in (
            ("5", "reallocated"),
            ("197", "pending"),
            ("198", "uncorrectable"),
            ("199", "crc"),
            ("media_errors", "media_errors"),
        ):
            if key in point["attrs"]:
                counters[name] = point["attrs"][key]["value" if key == "media_errors" else "raw_value"]
        disk["history"].append(dict(date=point["date"], temp=point["temp"], **counters))
    latest = disk["history"][0]
    previous = disk["history"][1] if len(history) > 1 else {}
    for name in ("pending", "uncorrectable"):
        if latest.get(name):
            issues.append(f"{name}: {latest[name]}")
    for name in ("crc", "media_errors", "reallocated"):
        if name in latest:
            delta = latest[name] - previous[name] if name in previous else None
            disk[f"{name}_delta"] = delta
            if delta and delta > 0:
                issues.append(f"{name} increased by {delta}")


def fleet(inventory, directory, now):
    report = dict(timestamp=now, hosts={}, healthy=True)
    errors = (OSError, ValueError, KeyError, TypeError, AttributeError)
    try:
        summary = {
            (item["device"]["host_id"], item["device"]["serial_number"]): item
            for item in api("summary")["summary"].values()
            if not item["device"]["archived"]
        }
    except errors:
        summary = {}
    for host, expected in inventory.items():
        try:
            evidence = json.loads((directory / f"{host}.json").read_text())
            if (
                evidence["host"] != host
                or not isinstance(evidence["serials"], list)
                or not isinstance(evidence["issues"], list)
                or not all(isinstance(i, str) for i in evidence["issues"])
                or not -60 <= now - evidence["timestamp"] <= 720
            ):
                raise ValueError
            attached = set(evidence["serials"])
        except errors:
            evidence = {"issues": ["missing, invalid or stale host evidence"]}
            attached = None
        disks = evidence["disks"] = []
        report["hosts"][host] = evidence
        for serial, role in expected.items():
            disk = dict(serial=serial, role=role, issues=[])
            disks.append(disk)
            if attached is not None and serial not in attached:
                disk["issues"].append("expected disk missing")
            entry = summary.get((host, serial))
            if not entry or not entry.get("smart"):
                disk["issues"].append("no SMART sample")
                continue
            try:
                uid = UUID(entry["device"]["scrutiny_uuid"])
                data = api(f"device/{uid}/details?duration_key=month")
                history = sorted(data["smart_results"], key=lambda row: row["date"], reverse=True)
                assess(disk, entry, history, now)
            except errors:
                disk["issues"].append("SMART details unavailable")
        if evidence["issues"] or any(d["issues"] for d in disks):
            report["healthy"] = False
    return report


def record_temperatures(report, path):
    # Scrutiny's weekly API averages each hour. Retain the original readings instead.
    now = report["timestamp"]
    try:
        previous = json.loads(path.read_text())
    except (OSError, ValueError):
        previous = {}
    current = {}
    for host in report["hosts"].values():
        for disk in host["disks"]:
            samples = disk["temperature_samples"] = []
            key = disk["serial"]
            saved = previous.get(key) if isinstance(previous, dict) else None
            if isinstance(saved, list):
                for pair in saved:
                    if (
                        isinstance(pair, list)
                        and len(pair) == 2
                        and all(isinstance(v, int) for v in pair)
                        and now - 7 * 86400 <= pair[0] <= now
                    ):
                        samples.append(pair)
            current[key] = samples
            if not isinstance(disk.get("temp"), int) or not disk.get("collector_date"):
                continue
            try:
                stamp = int(datetime.fromisoformat(disk["collector_date"]).timestamp())
            except (TypeError, ValueError, OverflowError):
                continue
            if now - 7 * 86400 <= stamp <= now and (not samples or stamp > samples[-1][0]):
                samples.append([stamp, disk["temp"]])
    try:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(current))
        tmp.replace(path)
    except OSError:
        print("Could not persist disk temperature history", file=sys.stderr)


if __name__ == "__main__":
    report = fleet(json.loads(Path(sys.argv[1]).read_text()), Path(sys.argv[2]), int(time.time()))
    record_temperatures(report, Path(os.environ["STATE_DIRECTORY"]) / "temperatures.json")
    print(json.dumps(report))
