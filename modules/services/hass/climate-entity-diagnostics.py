#!/usr/bin/env -S uv run --script
# /// script
# dependencies = ["websockets>=15,<17"]
# ///
"""Read-only fixed-entity mapping and bounded, categorized journal evidence."""

import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from websockets.sync.client import connect

ENTITY = "climate.master_suite"
# Five-minute margins around the assessment's recovered intervals, merged where overlapping.
WINDOWS = tuple(
    (datetime.fromisoformat(f"2026-11-10T{start}+00:00"),
     datetime.fromisoformat(f"2026-11-10T{end}+00:00"))
    for start, end in (
        ("06:15:00", "06:38:00"), ("08:44:00", "09:09:00"),
        ("09:39:00", "10:03:00"), ("10:42:00", "10:58:00"),
        ("13:43:00", "14:07:00"), ("14:39:00", "15:02:00"),
        ("15:34:00", "15:59:00"),
    )
)
CATEGORIES = (
    ("timeout", r"timed? out|timeout"),
    ("authentication", r"unauthori[sz]ed|forbidden|authentication|invalid.auth|\b40[13]\b"),
    ("rate_limited", r"rate.limit|too many requests|\b429\b"),
    ("connection_failure", r"connection.*(?:refused|reset|closed|failed|broken)|cannot connect|unable to connect|network.*unreachable"),
    ("unavailable", r"unavailable|offline|not responding"),
)


def request(socket, request_id, command, **fields):
    socket.send(json.dumps({"id": request_id, "type": command, **fields}))
    reply = json.loads(socket.recv(timeout=10))
    if (reply.get("id") != request_id or reply.get("type") != "result"
            or not reply.get("success")):
        raise ValueError("Read failed")
    return reply["result"]


def availability_summary(data):
    """Keep cached status only; never infer a connection failure from entity state."""
    source = data.get("recurrence-availability")
    if not isinstance(source, dict) or source.get("entity_id") != ENTITY:
        return {"status": "unknown", "reason": "Running HA diagnostics does not expose cached availability"}
    labels = {
        "current_temperature", "target_temperature", "current_heating_cooling_state",
        "target_heating_cooling_state", "temperature_display_units",
        "cooling_threshold_temperature", "heating_threshold_temperature",
        "current_relative_humidity", "target_relative_humidity", "other",
    }
    chars = source["characteristics"]
    connection = source["connection_available"]
    if type(connection) is not bool or not isinstance(chars, list) or not 1 <= len(chars) <= 64:
        raise ValueError("Incomplete cached availability")
    selected = []
    for char in chars:
        code = char["status_code"]
        if (char["type"] not in labels or type(char["available"]) is not bool
                or type(code) is not int or code not in {-1, 0, *range(-70412, -70400)}):
            raise ValueError("Unsupported characteristic status")
        selected.append({key: char[key] for key in ("type", "status_code", "available")})
    return {
        "status": "ok", "connection_available": connection, "characteristics": selected,
        "coverage": "Cached HA in-memory status at capture time, not a device poll or historical state. No characteristic values or identifiers.",
    }


def device_details(token, entry_id, device_id):
    if not isinstance(device_id, str) or not re.fullmatch(r"[A-Za-z0-9]+", device_id):
        raise ValueError("No registry-linked device")
    # HA verifies that the requested device belongs to this config entry.
    url = f"http://127.0.0.1:8123/api/diagnostics/config_entry/{entry_id}/device/{device_id}"
    with urlopen(Request(url, headers={"Authorization": "Bearer " + token}), timeout=10) as response:
        diagnostic = json.load(response)
    data = diagnostic["data"]
    device = data["device"]
    details = {"status": "ok", "source": "HA device-scoped HomeKit diagnostics; execution-time metadata only"}
    # The upstream diagnostics field is misspelled manfacturer in HA 2026.11.0.
    for field, value in {
        "manufacturer": device.get("manufacturer", device.get("manfacturer")),
        "model": device.get("model"), "firmware": device.get("sw_version"),
        "hardware_version": device.get("hw_version"),
        "ha_version": diagnostic["home_assistant"].get("version"),
    }.items():
        details[field] = value if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._()+/:-]{0,127}", value) else None
    transport = data["config-entry"]["data"].get("Connection")
    details["transport"] = transport if transport in {"IP", "BLE", "CoAP"} else "unknown"
    details["coverage"] = "Reported device metadata, not physical inspection, historical transport proof or endpoint association. No raw diagnostics, entity map, device IDs, pairing data, addresses or other entity states exported."
    try:
        details["availability"] = availability_summary(data)
    except (ValueError, KeyError, TypeError):
        details["availability"] = {"status": "unknown", "reason": "Unsupported cached availability response"}
    return details


def mapping(socket, token=None, include_network=False):
    entity = request(socket, 1, "config/entity_registry/get", entity_id=ENTITY)
    platform = entity["platform"]
    entry_id = entity["config_entry_id"]
    if (entity["entity_id"] != ENTITY or not re.fullmatch(r"[a-z0-9_]+", platform)
            or not re.fullmatch(r"[A-Za-z0-9]+", entry_id)):
        raise ValueError("Unsupported mapping")
    entries = request(socket, 2, "config_entries/get")
    entry = next(item for item in entries if item["entry_id"] == entry_id)
    if not re.fullmatch(r"[a-z0-9_]+", entry["domain"]):
        raise ValueError("Unsupported domain")
    state = entry["state"]
    result = {
        "entity_id": ENTITY,
        "platform": platform,
        "config_entry_id": entry_id,
        "integration_domain": entry["domain"],
        "integration_state": state if state in {
            "loaded", "not_loaded", "setup_error", "setup_retry", "migration_error",
            "failed_unload", "setup_in_progress", "unload_in_progress",
        } else "other",
        "entity_disabled": entity.get("disabled_by") is not None,
        "integration_disabled": entry.get("disabled_by") is not None,
    }
    if include_network:
        domains = {"unifi", "unifi_site_manager", "asuswrt", "asusrouter", "fritz",
                   "ubus", "mikrotik", "netgear", "tplink_omada", "opnsense", "pfsense", "ddwrt"}
        result["network_sources"] = {
            "controller_integrations": sorted({item["domain"] for item in entries
                                               if item.get("domain") in domains and not item.get("disabled_by")}),
            "association_events": "not_collected",
            "coverage": "Configured HA controller domains and local service/routing metadata only; no controller login or LAN discovery scan. No verified thermostat-to-AP/client association or authenticated controller event source has been established. A default gateway alone cannot supply client events.",
        }
        units = ["unifi.service", "dnsmasq.service", "kea-dhcp4.service", "dhcpd4.service", "adguardhome.service"]
        try:
            local = subprocess.run(["systemctl", "is-active", *units], capture_output=True,
                                   text=True, check=False, timeout=3)
            result["network_sources"]["active_local_services"] = [
                unit for unit, status in zip(units, local.stdout.splitlines(), strict=True) if status == "active"
            ]
        except (OSError, ValueError, subprocess.SubprocessError):
            result["network_sources"]["active_local_services"] = "unknown"
        try:
            routes = subprocess.run(["ip", "-j", "route", "show", "default"], capture_output=True,
                                    text=True, check=True, timeout=3)
            routes = json.loads(routes.stdout)
            if not isinstance(routes, list):
                raise ValueError("Unsupported routing metadata")
            result["network_sources"]["default_route_present"] = bool(routes)
        except (OSError, ValueError, subprocess.SubprocessError):
            result["network_sources"]["default_route_present"] = "unknown"
    if token is not None:
        try:
            if platform != "homekit_controller" or entry["domain"] != "homekit_controller":
                raise ValueError("Unsupported device diagnostics")
            result["device"] = device_details(token, entry_id, entity.get("device_id"))
        except (OSError, ValueError, KeyError, TypeError) as error:
            result["device"] = {"status": "unknown", "error_type": type(error).__name__}
    return result


def journal_summary(text, entity_mapping, windows=WINDOWS, recurrence=False):
    counts = Counter()
    matched_times = []
    window_records = 0
    binary_messages = 0
    decoded_byte_messages = 0
    events = []
    retained_times = []
    checker_reports = []
    checker_times = []
    malformed_checker_reports = 0
    domain = re.escape(entity_mapping["integration_domain"])
    platform = re.escape(entity_mapping["platform"])
    logger = re.compile(r"\[homeassistant\.components\.(?:" + domain + "|" + platform + r")(?:\.[^\]]*)?\]")
    identity = re.compile(
        r"(?<![A-Za-z0-9_.])(?:" + re.escape(ENTITY) + "|"
        + re.escape(entity_mapping["config_entry_id"]) + r")(?![A-Za-z0-9_.])"
    )
    for line in text.splitlines():
        record = json.loads(line)
        observed = datetime.fromtimestamp(int(record["__REALTIME_TIMESTAMP"]) / 1_000_000, timezone.utc)
        if not any(start <= observed <= end for start, end in windows):
            continue
        message = record.get("MESSAGE")
        if isinstance(message, list) and all(
                type(value) is int and 0 <= value <= 255 for value in message):
            try:
                message = bytes(message).decode("utf-8")
                decoded_byte_messages += 1
            except UnicodeDecodeError:
                pass
        if not isinstance(message, str):
            binary_messages += 1
        if recurrence and record.get("_SYSTEMD_UNIT") == "hass-health.service":
            try:
                # systemd lifecycle messages and completion samples are not HA reports.
                if isinstance(message, str) and not message.startswith("{"):
                    continue
                report = json.loads(message)
                if not isinstance(report, dict):
                    raise ValueError("Unsupported checker report")
                if report.get("schema_version") != 1 or report.get("kind") == "ha_monitor_sample":
                    continue
                critical = report["checks"]["critical_entities"]
                if critical["status"] not in {"healthy", "unhealthy", "unknown"}:
                    raise ValueError("Unsupported checker status")
                reported_at = utc_time(report["observed_at"])
                if not windows[0][0] <= reported_at <= windows[0][1]:
                    continue
                failures = [failure["state"] for failure in critical.get("failures", [])
                            if failure.get("entity_id") == ENTITY
                            and failure.get("state") in {"missing", "unknown", "unavailable"}]
                checker_times.append(reported_at.isoformat())
                if len(checker_reports) < 100:
                    checker_reports.append({
                        "observed_at": reported_at.isoformat(),
                        "critical_entities_status": critical["status"],
                        "entity_failures": failures,
                    })
            except (ValueError, KeyError, TypeError):
                malformed_checker_reports += 1
            continue
        window_records += 1
        retained_times.append(observed.isoformat())
        if not isinstance(message, str):
            continue
        message = re.sub(r"\x1b\[[0-9;]*m", "", message)
        header = re.match(
            r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(?:[.,]\d+)? "
            r"(ERROR|WARNING|CRITICAL) \([^\r\n)]+\) (\[[^\r\n\]]+\]) (.*)",
            message, re.S,
        )
        if not header:
            continue
        severity, component, body = header.groups()
        if identity.search(body):
            scope = "entity_or_config_entry"
        elif logger.fullmatch(component):
            scope = "integration_wide_not_entity_specific"
        elif recurrence and re.fullmatch(r"\[aiohomekit(?:\.[A-Za-z0-9_]+)*\]", component):
            scope = "homekit_library_not_entity_specific"
        else:
            continue
        categories = [code for code, pattern in CATEGORIES if re.search(pattern, body, re.I)]
        categories = categories or ["unclassified_warning_or_error"]
        for category in categories:
            counts[scope, category] += 1
        matched_times.append(observed.isoformat())
        if recurrence and len(events) < 100:
            events.append({
                "observed_at": observed.isoformat(),
                "america_chicago": observed.astimezone(ZoneInfo("America/Chicago")).isoformat(),
                "scope": scope, "categories": categories,
                "severity": severity,
                "exception_types": sorted(set(re.findall(
                    r"\b(TimeoutError|ConnectionError|ConnectionResetError|ConnectionRefusedError|"
                    r"AuthenticationError|InvalidAuthError|DisconnectedError|OSError)\b", body))),
            })
    summary = {
        "windows": [{"start": start.isoformat(), "end": end.isoformat()} for start, end in windows],
        "retained_records_in_windows": window_records,
        "decoded_byte_messages": decoded_byte_messages,
        "nontext_messages_not_classified": binary_messages,
        "matched_records": len(matched_times),
        "first_match": min(matched_times) if matched_times else None,
        "last_match": max(matched_times) if matched_times else None,
        "category_counts": [{"scope": scope, "category": category, "count": count}
                            for (scope, category), count in sorted(counts.items())],
        "coverage": "Retained warning/error headers matching the entity/config entry or mapped component logger only. Integration-wide errors are not attributed to this thermostat. Category counts can overlap. Retention is aggregated, not verified for each window. Separate traceback records are not reconstructed and can lose category attribution. Zero matches do not prove absence of errors or journal retention.",
    }
    if recurrence:
        summary.update({
            "retention_by_window": [{
                "start": windows[0][0].isoformat(), "end": windows[0][1].isoformat(),
                "retained_ha_records": window_records,
                "first_retained_ha_record": min(retained_times) if retained_times else None,
                "last_retained_ha_record": max(retained_times) if retained_times else None,
                "matched_records": len(matched_times),
                "checker_reports": len(checker_times),
                "first_retained_checker_report": min(checker_times, default=None),
                "last_retained_checker_report": max(checker_times, default=None),
            }],
            "events": events, "matching_events_not_exported": len(matched_times) - len(events),
            "checker_reports": checker_reports,
            "checker_reports_not_exported": len(checker_times) - len(checker_reports),
            "malformed_checker_records_not_classified": malformed_checker_reports,
            "coverage": "One bounded retained journal window, not continuous retention proof. Entity/config-entry text matches, mapped-component and aiohomekit-library evidence have separate scopes; neither integration nor library scope proves this device failed. Counts can overlap. Only traceback text inside the same MESSAGE is classified; separate continuation records are not associated and may lose exception/category evidence. Zero matches do not prove absent errors. Checker reports are retained samples, not continuous state; an empty entity_failures list is not a state observation. Gatus/incident timing must come from existing evidence, not this reader. No assessment rescoring.",
        })
    return summary


def utc_time(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() != timedelta(0):
        raise ValueError("Explicit UTC timestamp required")
    return parsed.astimezone(timezone.utc)


def incident_window(start, cutoff, recovered, now):
    start, cutoff = utc_time(start), utc_time(cutoff)
    recovery = utc_time(recovered) if recovered else None
    if not start <= cutoff <= now or (recovery is not None and not start <= recovery <= cutoff):
        raise ValueError("Invalid incident bounds")
    lead = start - timedelta(minutes=5)
    requested_end = min(cutoff, recovery + timedelta(minutes=5)) if recovery else cutoff
    end = min(requested_end, lead + timedelta(minutes=30))
    return ((lead, end),), {
        "incident_start": start.isoformat(), "capture_cutoff": cutoff.isoformat(),
        "reported_recovery": recovery.isoformat() if recovery else None,
        "recovery_status": "reported_not_independently_verified" if recovery else "unrecovered_at_cutoff_as_reported",
        "window_start": lead.isoformat(), "window_end": end.isoformat(),
        "america_chicago_start": lead.astimezone(ZoneInfo("America/Chicago")).isoformat(),
        "america_chicago_end": end.astimezone(ZoneInfo("America/Chicago")).isoformat(),
        "truncated_at_30_minutes": end < requested_end,
        "full_recovery_margin_included": recovery is not None and end >= recovery + timedelta(minutes=5),
        "bounds_source": "Caller-supplied human/checker incident evidence; not inferred from aggregate failures",
    }


def current_state(token):
    with urlopen(Request("http://127.0.0.1:8123/api/states/" + ENTITY,
                         headers={"Authorization": "Bearer " + token}), timeout=10) as response:
        state = json.load(response)
    if state["entity_id"] != ENTITY:
        raise ValueError("Unexpected entity")
    return {
        "entity_id": ENTITY,
        "state": state["state"] if state["state"] in {
            "unavailable", "unknown", "off", "heat", "cool", "heat_cool", "auto", "dry", "fan_only",
        } else "other",
        "last_changed": utc_time(state["last_changed"]).isoformat(),
        "last_updated": utc_time(state["last_updated"]).isoformat(),
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "coverage": "Current snapshot only, not state or mapping during an earlier incident. Device diagnostics, when available, report metadata rather than physical verification. Endpoint association is not established.",
    }


def read_mapping(token, device=False, network=False):
    with connect("ws://127.0.0.1:8123/api/websocket", open_timeout=10,
                 close_timeout=1, max_size=16 * 1024 * 1024, proxy=None) as socket:
        if json.loads(socket.recv(timeout=10)).get("type") != "auth_required":
            raise ValueError("Unexpected handshake")
        socket.send(json.dumps({"type": "auth", "access_token": token}))
        if json.loads(socket.recv(timeout=10)).get("type") != "auth_ok":
            raise ValueError("Authentication failed")
        return mapping(socket, token if device else None, network)


def save_private(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, sort_keys=True))
    temporary.chmod(0o600)
    temporary.replace(path)


def automatic_capture(args):
    """Reserve bounded attempts before HA reads; never change checker health."""
    sample = json.loads(args.automatic_request.read_text())
    observed = utc_time(sample["observed_at"])
    now = datetime.now(timezone.utc)
    if not 0 <= (now - observed).total_seconds() <= 180:
        raise ValueError("Stale checker request")
    state_path = args.state_directory / "incident.json"
    try:
        previous = json.loads(state_path.read_text())
    except FileNotFoundError:
        previous = {"last_processed": "1970-01-01T00:00:00+00:00", "active": False}
    if observed <= utc_time(previous["last_processed"]):
        return 0
    previous["last_processed"] = observed.isoformat()
    state = sample["state"]
    if state not in {"available", "unavailable", "unknown", "missing"}:
        raise ValueError("Invalid checker state")
    phase = None
    if state == "unavailable":
        if not previous["active"]:
            previous.update(active=True, incident_start=observed.isoformat(), attempts=0)
        if previous["attempts"] < 3:
            previous["attempts"] += 1
            phase = "unavailable"
    elif state == "available" and previous["active"]:
        previous["active"] = False
        phase = "recovery"
    # Persist before I/O: a killed/failed read consumes its attempt, not a retry loop.
    save_private(state_path, previous)
    if phase is None:
        return 0
    result = {
        "kind": "ha_climate_recurrence_capture", "schema_version": 1,
        "incident_start": previous["incident_start"], "phase": phase,
        "checker_observed_at": observed.isoformat(), "observed_at": now.isoformat(),
        "entity_id": ENTITY, "attempt": previous["attempts"],
        "coverage": "At most three failure snapshots and one recovery snapshot per observed incident. Checker samples can miss shorter outages; a changed state during capture is not incident-time proof. Failed attempts are bounded and consumed. No device poll, reconnect, service call, logging change or active network probe.",
    }
    try:
        token = args.token_file.read_text().strip()
        if not token:
            raise ValueError("Missing credential")
        result["mapping"] = read_mapping(token, device=True, network=True)
        result["current_state"] = current_state(token)
        result["status"] = "ok" if result["mapping"].get("device", {}).get("availability", {}).get("status") == "ok" else "partial"
    except Exception as error:
        result.update(status="unknown", error_type=type(error).__name__)
    save_private(args.state_directory / "latest.json", result)
    print(json.dumps(result, sort_keys=True), flush=True)
    return 0


def main():
    global ENTITY
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--entity", choices=("climate.master_suite", "climate.main_floor"), default=ENTITY)
    parser.add_argument("--incident-start")
    parser.add_argument("--incident-cutoff")
    parser.add_argument("--recovered-at", default="")
    parser.add_argument("--automatic-request", type=Path)
    parser.add_argument("--state-directory", type=Path)
    parser.add_argument("--token-file", type=Path, default=Path("/run/agenix/ha-service-token"))
    parser.add_argument("--network-sources", action="store_true")
    args = parser.parse_args()
    recurrence = any((args.incident_start, args.incident_cutoff, args.recovered_at))
    if args.automatic_request:
        if recurrence or not args.state_directory or args.entity != ENTITY:
            raise ValueError("Automatic capture requires its fixed entity and state directory, not incident arguments")
        return automatic_capture(args)
    ENTITY = args.entity
    if recurrence and not (args.incident_start and args.incident_cutoff):
        raise ValueError("Both incident bounds required")
    windows, incident = (incident_window(args.incident_start, args.incident_cutoff,
                                        args.recovered_at, datetime.now(timezone.utc))
                         if recurrence else (WINDOWS, None))
    token = args.token_file.read_text().strip()
    entity_mapping = read_mapping(token, device=recurrence, network=args.network_sources)
    if args.network_sources and not recurrence:
        print(json.dumps({"observed_at": datetime.now(timezone.utc).isoformat(),
                          "mapping": entity_mapping}, sort_keys=True))
        return 0
    state = None
    if recurrence:
        try:
            state = current_state(token)
        except (OSError, ValueError, KeyError, TypeError) as error:
            state = {"status": "unknown", "error_type": type(error).__name__}
    try:
        units = ["-u", "home-assistant.service"]
        if recurrence:
            units += ["-u", "hass-health.service"]
        timestamp_format = "%Y-%m-%d %H:%M:%S.%f UTC" if recurrence else "%Y-%m-%d %H:%M:%S UTC"
        journal = subprocess.run(
            ["journalctl", *units, "--since", windows[0][0].strftime(timestamp_format),
             # JSON output otherwise replaces fields over 4096 bytes with null.
             "--until", windows[-1][1].strftime(timestamp_format), "-o", "json", "--all", "--no-pager"],
            capture_output=True, text=True, check=True, timeout=20,
        )
        summary = journal_summary(journal.stdout, entity_mapping, windows, recurrence)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        summary = {"status": "unknown", "error_type": type(error).__name__}
    result = {
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "mapping": entity_mapping, "journal": summary,
        "omitted": ["titles", "unique_ids", "device_ids", "attributes", "options", "credentials", "addresses", "raw_messages", "free_form_errors"],
    }
    if recurrence:
        result.update({"incident": incident, "current_state": state, "transport_metadata": {
            "association": "unknown", "collected": False,
            "reason": "No verified entity-to-endpoint association; no socket, route, neighbor reads or active probes",
        }})
    print(json.dumps(result, sort_keys=True))
    return 0 if summary.get("retained_records_in_windows") and (not recurrence or (
        state.get("status") != "unknown" and entity_mapping["device"]["status"] == "ok"
    )) else 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print(json.dumps({"status": "unknown", "error_type": type(error).__name__}))
        sys.exit(2)
