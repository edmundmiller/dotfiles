"""Read Apple recovery locally; export only coverage and median directions."""
import json
import socket
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from statistics import median

SQL = """
BEGIN READ ONLY;
SET LOCAL TIME ZONE 'America/Chicago';
SET LOCAL statement_timeout = '20s';
WITH connection AS (
 SELECT user_id, last_synced_at FROM user_connection WHERE lower(provider) = 'apple'
), daily AS (
 SELECT CASE t.code WHEN 'resting_heart_rate' THEN 'restingHeartRate' ELSE 'hrv' END AS metric,
 ds.id AS source, d.recorded_at::date AS date,
 percentile_cont(0.5) WITHIN GROUP (ORDER BY d.value::float) AS value
 FROM data_point_series d
 JOIN series_type_definition t ON t.id = d.series_type_definition_id
 JOIN data_source ds ON ds.id = d.data_source_id
 WHERE lower(ds.provider) = 'apple' AND ds.user_id = (SELECT user_id FROM connection)
 AND t.code IN ('resting_heart_rate', 'heart_rate_variability_sdnn')
 AND d.recorded_at >= current_date - 34 AND d.recorded_at <= now() AND d.value > 0
 GROUP BY t.code, ds.id, d.recorded_at::date
 UNION ALL
 SELECT 'sleepHours', ds.id, e.end_datetime::date,
 max(s.sleep_total_duration_minutes) / 60.0
 FROM event_record e JOIN sleep_details s ON s.record_id = e.id
 JOIN data_source ds ON ds.id = e.data_source_id
 WHERE lower(ds.provider) = 'apple' AND ds.user_id = (SELECT user_id FROM connection)
 AND e.category = 'sleep' AND s.is_nap IS NOT TRUE
 AND s.sleep_total_duration_minutes > 0 AND s.sleep_total_duration_minutes <= 1440
 AND e.end_datetime >= current_date - 34 AND e.end_datetime <= now()
 AND e.start_datetime < e.end_datetime
 GROUP BY ds.id, e.end_datetime::date
), raw AS (
 SELECT CASE t.code WHEN 'resting_heart_rate' THEN 'restingHeartRate' ELSE 'hrv' END AS metric,
 ds.id AS source, ds.device_type::text AS device_type, d.recorded_at AS observed, d.created_at AS arrived,
 d.value > 0 AS eligible
 FROM data_point_series d
 JOIN series_type_definition t ON t.id = d.series_type_definition_id
 JOIN data_source ds ON ds.id = d.data_source_id
 WHERE lower(ds.provider) = 'apple' AND ds.user_id = (SELECT user_id FROM connection)
 AND t.code IN ('resting_heart_rate', 'heart_rate_variability_sdnn')
 AND d.recorded_at >= current_date - 34 AND d.recorded_at <= now()
 UNION ALL
 SELECT 'sleepHours', ds.id, ds.device_type::text, e.end_datetime, e.created_at,
 s.is_nap IS NOT TRUE AND s.sleep_total_duration_minutes > 0
 AND s.sleep_total_duration_minutes <= 1440 AND e.start_datetime < e.end_datetime
 FROM event_record e LEFT JOIN sleep_details s ON s.record_id = e.id
 JOIN data_source ds ON ds.id = e.data_source_id
 WHERE lower(ds.provider) = 'apple' AND ds.user_id = (SELECT user_id FROM connection)
 AND e.category = 'sleep' AND e.end_datetime >= current_date - 34 AND e.end_datetime <= now()
), diagnostics AS (
 SELECT r.metric, row_number() OVER (PARTITION BY r.metric ORDER BY r.source) AS source,
 r.source AS key, r.device_type AS "deviceType",
 count(DISTINCT observed::date) AS days,
 count(DISTINCT observed::date) FILTER (WHERE eligible) AS "eligibleDays",
 max(observed::date) AS latest,
 max(observed::date) FILTER (WHERE eligible) AS "eligibleLatest",
 max(arrived) AS "latestArrival"
 FROM raw r
 GROUP BY r.metric, r.source, r.device_type
)
SELECT json_build_object('through', current_date, 'connections', (SELECT count(*) FROM connection),
 'syncFresh', (SELECT count(*) = 1 AND max(last_synced_at) BETWEEN now() - interval '24 hours' AND now() FROM connection),
 'sources', (SELECT coalesce(json_agg(diagnostics), '[]') FROM diagnostics),
 'daily', (SELECT coalesce(json_agg(json_build_object('metric', d.metric, 'source', d.source, 'date', d.date, 'value', d.value)), '[]')
 FROM daily d));
ROLLBACK;
"""


def selected_sources(evidence):
    today = date.fromisoformat(evidence["through"])
    days_by_source = {}
    for reading in evidence["daily"]:
        observed = date.fromisoformat(reading["date"])
        if today - timedelta(days=34) <= observed <= today:
            days_by_source.setdefault((reading["metric"], reading["source"]), set()).add(observed)
    choices = {}
    for (metric, source), days in days_by_source.items():
        latest = max(days)
        rank = (latest < today - timedelta(days=1), -len(days), -latest.toordinal(), source)
        if metric not in choices or rank < choices[metric][0]:
            choices[metric] = (rank, source)
    return {metric: choice[1] for metric, choice in choices.items()}


def summarize(evidence, now):
    if evidence["connections"] != 1:
        raise ValueError("Recovery requires exactly one Apple connection")
    today = date.fromisoformat(evidence["through"])
    selected = selected_sources(evidence)
    trends = []
    for metric in ("sleepHours", "restingHeartRate", "hrv"):
        readings = {date.fromisoformat(r["date"]): float(r["value"]) for r in evidence["daily"]
                    if r["metric"] == metric and r["source"] == selected.get(metric)
                    and today - timedelta(days=34) <= date.fromisoformat(r["date"]) <= today}
        recent = [v for d, v in readings.items() if (today - d).days < 7]
        baseline = [v for d, v in readings.items() if (today - d).days >= 7]
        latest = max(readings) if readings else None
        trend = "unknown"
        if evidence["syncFresh"] and len(recent) >= 4 and len(baseline) >= 14 and (today - latest).days <= 1:
            current, previous = median(recent), median(baseline)
            trend = "lower" if current < previous else "higher" if current > previous else "unchanged"
        trends.append({"metric": metric, "recentDays": len(recent), "baselineDays": len(baseline),
                       "latestDate": latest.isoformat() if latest else None, "trend": trend})
    return {"version": 1, "source": "Open Wearables Apple Health", "checkedAt": now.isoformat().replace("+00:00", "Z"),
            "through": today.isoformat(), "syncFresh": bool(evidence["syncFresh"]), "hrvMethod": "SDNN", "trends": trends}


def diagnostics(evidence):
    # Never export measurements, names, source IDs, user IDs or raw journal lines.
    report = {key: evidence[key] for key in ("through", "connections", "syncFresh")}
    selected = selected_sources(evidence)
    report["sources"] = [{**{k: v for k, v in row.items() if k != "key"},
                          "selected": selected.get(row["metric"]) == row["key"]} for row in evidence["sources"]]
    revision = subprocess.run(["git", "-C", "/var/lib/open-wearables", "rev-parse", "HEAD"],
                              text=True, capture_output=True, timeout=10)
    report["serverRevision"] = revision.stdout.strip() if revision.returncode == 0 else None
    report["logs"] = []
    imports = {}
    outcomes = {}
    for container in ("backend__open-wearables", "celery-worker__open-wearables"):
        result = subprocess.run(["journalctl", "-t", container, "--since", "7 days ago",
                                 "-n", "20000", "--no-pager", "-o", "json"],
                                text=True, capture_output=True, timeout=20)
        events = [json.loads(line) for line in result.stdout.splitlines()] if result.returncode == 0 else []
        messages = [str(event.get("MESSAGE", "")).lower() for event in events]
        for event in events:
            message = str(event.get("MESSAGE", ""))
            try:
                item = json.JSONDecoder().raw_decode(message[message.index("{"):])[0]
            except (ValueError, TypeError):
                continue
            if not isinstance(item, dict) or item.get("provider") != "apple":
                continue
            timestamp = datetime.fromtimestamp(int(event["__REALTIME_TIMESTAMP"]) / 1e6, timezone.utc).isoformat()
            action = item.get("action")
            if action in ("apple_sdk_import_complete", "apple_sdk_records_dropped", "apple_sdk_validation_failed", "apple_sdk_import_failed"):
                day = timestamp[:10]
                counts = imports.setdefault(day, {"day": day, "completed": 0, "incomingRecords": 0,
                    "incomingSleep": 0, "sleepSaved": 0, "dropped": 0, "validationFailures": 0, "importFailures": 0})
                counts["completed"] += action == "apple_sdk_import_complete"
                for field, key in (("incoming_records", "incomingRecords"), ("incoming_sleep", "incomingSleep"),
                                   ("sleep_saved", "sleepSaved"), ("dropped_count", "dropped")):
                    counts[key] += int(item.get(field, 0) or 0)
                counts["validationFailures"] += action == "apple_sdk_validation_failed"
                counts["importFailures"] += action == "apple_sdk_import_failed"
            if action == "sdk_logs_received":
                data_type = str(item.get("native_data_type") or item.get("data_type") or "").lower()
                metric = "restingHeartRate" if "resting" in data_type and "heart" in data_type else \
                         "sleepHours" if "sleep" in data_type else "hrv" if "variability" in data_type else None
                if metric and (metric not in outcomes or timestamp > outcomes[metric]["at"]):
                    outcomes[metric] = {"metric": metric, "at": timestamp,
                        "success": item.get("success") if isinstance(item.get("success"), bool) else None,
                        "records": item.get("record_count") if isinstance(item.get("record_count"), int) else None}
        batch = [event for event, message in zip(events, messages)
                 if "apple_sdk_batch_received" in message or "apple sync batch received" in message]
        report["logs"].append({"container": container, "readable": result.returncode == 0, "lines": len(events),
                               "batches": len(batch), "latestBatchAt":
                               datetime.fromtimestamp(int(batch[-1]["__REALTIME_TIMESTAMP"]) / 1e6, timezone.utc).isoformat() if batch else None,
                               "succeeded": sum("process_sdk_upload" in m and "succeeded" in m for m in messages),
                               "failed": sum("process_sdk_upload" in m and ("failed" in m or "error" in m) for m in messages),
                               "databaseErrors": sum("pg_filenode.map" in m or "misconf" in m for m in messages)})
    queue = subprocess.run(["podman", "exec", "redis__open-wearables", "redis-cli", "llen", "sdk_sync"],
                           text=True, capture_output=True, timeout=10)
    report["queued"] = int(queue.stdout.strip()) if queue.returncode == 0 and queue.stdout.strip().isdigit() else None
    report["imports"] = sorted(imports.values(), key=lambda row: row["day"])
    report["deviceOutcomes"] = list(outcomes.values())
    storage = subprocess.run(["podman", "exec", "backend__open-wearables", "printenv", "RAW_PAYLOAD_STORAGE"],
                             text=True, capture_output=True, timeout=10)
    mode = storage.stdout.strip()
    report["rawStorage"] = mode if mode in ("disabled", "log", "s3") else \
                           "disabled" if storage.returncode == 1 and not storage.stderr else "unknown"
    return report


if __name__ == "__main__":
    if socket.gethostname() != "nuc-lab" or not Path("/var/lib/nuc-cutover/open-wearables-live").is_file():
        raise SystemExit("Open Wearables is not live on Lab")
    if sys.argv[1:] not in ([], ["--diagnose"]):
        raise SystemExit("Only --diagnose is supported")
    result = subprocess.run([
        "podman", "exec", "-i", "--user", "postgres", "postgres__open-wearables",
        "psql", "-XAtq", "-v", "ON_ERROR_STOP=1", "-U", "open-wearables", "-d", "open-wearables",
    ], input=SQL, text=True, capture_output=True, timeout=30)
    if result.returncode:
        raise SystemExit("Open Wearables read-only query failed; details suppressed")
    evidence = json.loads(result.stdout)
    print(json.dumps(diagnostics(evidence) if sys.argv[1:] else summarize(evidence, datetime.now(timezone.utc))))
