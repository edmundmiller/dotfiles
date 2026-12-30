#!/usr/bin/env python3
"""Publish local HA monitor status and inspect Gatus without exporting HA contents."""

import argparse
import base64
from collections import Counter
from datetime import UTC, datetime, timedelta
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, HTTPServer
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
from urllib.error import HTTPError
from urllib.request import urlopen

READY = Path("/var/lib/hass-health/nuc-ha-runtime-gatus.ready")
STATUS = Path("/run/hass-health/status.json")
ENDPOINT = "/api/v1/endpoints/smart-home_home-assistant-runtime/statuses?pageSize=1500"
MAX_AGE = 300
# The checker runs every two minutes, so this covers at least two runs.
COMPARE_TIMEOUT = 360
CRITICAL_ENTITIES = {
    "climate.main_floor", "climate.master_suite", "script.goodnight",
    "script.good_morning", "script.get_ready_for_bed",
}


def timestamp(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def read_status(path):
    try:
        sample = json.loads(path.read_text())
        age = (datetime.now(UTC) - timestamp(sample["observed_at"])).total_seconds()
        fresh = 0 <= age <= MAX_AGE
        return {
            "status": ("healthy" if sample["success"] is True else "unhealthy") if fresh else "unknown",
            "fresh": fresh,
            "sampled_at": sample["observed_at"],
        }
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {"status": "unknown", "fresh": False, "sampled_at": None}


def report_failures(report):
    """Stable names for each failure, so two reports can be compared."""
    names = {
        # HA alternates between these two states while a device is unreachable.
        "integrations": lambda item: f"{item['domain']}/{item['entry_id']}:"
            + ("setup_retry" if item["state"] == "setup_in_progress" else item["state"]),
        "repairs": lambda item: f"{item['domain']}/{item['issue_id']}:{item['severity']}",
        "critical_entities": lambda item: item["entity_id"],
        "recent_traces": lambda item: f"{item['domain']}/{item['item_id']}",
    }
    failures = set()
    for check, result in report["checks"].items():
        if result["status"] == "healthy":
            continue
        if result.get("failures"):
            failures.update(f"{check}:{names[check](item)}" for item in result["failures"])
        else:
            failures.add(f"{check}:{result['status']}")
    return sorted(failures)


def latest_report(since):
    journal = subprocess.run(
        ["journalctl", "-u", "hass-health.service", "--since", since.isoformat(), "-o", "cat", "--no-pager"],
        check=True, capture_output=True, text=True, timeout=20,
    )
    reports = [json.loads(line) for line in journal.stdout.splitlines() if line.startswith("{")]
    reports = [item for item in reports if "checks" in item and timestamp(item["observed_at"]) >= since]
    return max(reports, key=lambda item: timestamp(item["observed_at"]), default=None)


def baseline(_args):
    """Record what already fails. Without a recent report, assume nothing does."""
    report = latest_report(datetime.now(UTC) - timedelta(seconds=MAX_AGE))
    return {
        "observed_at": report["observed_at"] if report else None,
        "failures": report_failures(report) if report else [],
    }


def compare(args):
    """Wait for a report newer than this call that has no failure absent from the baseline."""
    known = set(json.loads(base64.b64decode(args.baseline))["failures"]) if args.baseline else set()
    since = datetime.now(UTC)
    deadline = time.monotonic() + COMPARE_TIMEOUT
    while True:
        report = latest_report(since)
        failures = set(report_failures(report)) if report else set()
        # An unreachable device is ordinary household churn, not a broken deploy,
        # even when it drops off mid-rollout or no baseline exists. HA itself, broken
        # setups, Repairs, critical entities and script errors still count.
        unreachable = {name for name in failures if name.startswith("integrations:") and name.endswith(":setup_retry")}
        result = {
            "observed_at": report["observed_at"] if report else None,
            "new_failures": sorted(failures - known - unreachable),
            "existing_failures": sorted((failures & known) - unreachable),
            "unreachable_devices": sorted(unreachable),
        }
        result["passed"] = report is not None and not result["new_failures"]
        if result["passed"] or time.monotonic() >= deadline:
            return result
        time.sleep(10)


def publish(args):
    result = os.environ["SERVICE_RESULT"]
    # The unit accepts the checker's unhealthy and unknown exit codes, so systemd
    # calls those runs successful. They must still publish as failures.
    if result == "success" and os.environ["EXIT_STATUS"] != "0":
        result = "exit-code"
    sample = {
        "schema_version": 1,
        "kind": "ha_monitor_sample",
        "observed_at": datetime.now(UTC).isoformat(),
        "success": result == "success",
        "service_result": result,
    }
    temporary = args.status_file.with_suffix(".tmp")
    temporary.write_text(json.dumps(sample))
    temporary.chmod(0o644)
    temporary.replace(args.status_file)
    return sample


def home_runtime_status():
    # Preserve the owner's timestamp, including when it reports a real failure.
    url = "https://homeassistant.cinnamon-rooster.ts.net/runtime/health"
    try:
        try:
            response = urlopen(url, timeout=3)
        except HTTPError as error:
            response = error
        with response:
            body = response.read(1025)
            if len(body) > 1024:
                raise ValueError("Oversized HA runtime status")
            sample = json.loads(body)
            observed = timestamp(sample["sampled_at"])
            status = sample["status"]
            if (
                response.geturl() == url
                and sample["fresh"] is True
                and 0 <= (datetime.now(UTC) - observed).total_seconds() <= MAX_AGE
                and (response.status, status) in ((200, "healthy"), (503, "unhealthy"))
            ):
                return {"status": status, "fresh": True, "sampled_at": observed.isoformat()}
    except (HTTPException, OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return {"status": "unknown", "fresh": False, "sampled_at": None}


def serve(args):
    remote = Path("/run/hass-home-moved").is_file()

    class Handler(BaseHTTPRequestHandler):
        # Bound an unfinished local request so later Gatus probes can proceed.
        timeout = 5

        def do_GET(self):
            if self.path != "/health":
                self.send_error(404)
                return
            status = home_runtime_status() if remote else read_status(args.status_file)
            body = json.dumps(status).encode()
            self.send_response(200 if status["status"] == "healthy" else 503)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            pass

    # No HA token, report contents, or tailnet/firewall listener in this process.
    with HTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.serve_forever()


def fetch(url):
    with urlopen(url, timeout=10) as response:
        return json.load(response)


def integration_network_snapshot(domain):
    """Read saved endpoints and passive kernel state; never export addresses/data."""
    socket_name, socket_args = {
        "roomba": ("mqtt_sockets", ["ss", "-Htn", "dport", "=", ":8883"]),
        "brother": ("snmp_sockets", ["ss", "-Hun", "dport", "=", ":161"]),
    }[domain]
    report = {"observed_at": datetime.now(UTC).isoformat(), "entries": []}
    addresses = {}
    try:
        with Path("/var/lib/hass/.storage/core.config_entries").open() as source:
            entries = json.load(source)["data"]["entries"]
    except (OSError, ValueError, KeyError) as error:
        report["error_type"] = type(error).__name__
        return addresses, report
    for entry in entries:
        if entry["domain"] != domain:
            continue
        item = {"entry_id": entry["entry_id"], "saved_address_supported": False}
        report["entries"].append(item)
        try:
            address = ipaddress.ip_address(entry["data"].get("host", ""))
        except ValueError:
            continue
        # No DNS, discovery, active probes, credentials, or arbitrary command text.
        if not any(address in ipaddress.ip_network(cidr)
                   for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
            continue
        host = str(address)
        addresses.setdefault(host, []).append(entry["entry_id"])
        item["saved_address_supported"] = True
        for name, argv in (
            ("route", ["ip", "-j", "route", "get", host]),
            ("neighbor", ["ip", "-j", "neigh", "show", "to", host]),
            (socket_name, [*socket_args[:2], "dst", host, *socket_args[2:]]),
        ):
            try:
                output = subprocess.run(argv, check=True, capture_output=True, text=True, timeout=5).stdout
                if name == socket_name:
                    states = {line.split()[0] for line in output.splitlines() if line.strip()}
                    item[name] = sorted(states.intersection({
                        "ESTAB", "SYN-SENT", "SYN-RECV", "FIN-WAIT-1", "FIN-WAIT-2",
                        "TIME-WAIT", "CLOSE-WAIT", "LAST-ACK", "CLOSING", "CLOSE", "UNKNOWN", "UNCONN",
                    }))
                elif name == "route":
                    item[name] = [{"type": route.get("type", "unicast"),
                                   "via_gateway": "gateway" in route} for route in json.loads(output)]
                    for route in item[name]:
                        if route["type"] not in {"unicast", "unreachable", "prohibit", "blackhole", "local", "broadcast"}:
                            route["type"] = "unknown"
                else:
                    states = {state for neighbor in json.loads(output) for state in neighbor.get("state", [])}
                    item[name] = sorted(states.intersection({
                        "PERMANENT", "NOARP", "STALE", "REACHABLE", "NONE", "INCOMPLETE",
                        "DELAY", "PROBE", "FAILED",
                    }))
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                item[name] = {"error_type": type(error).__name__}
    return addresses, report


def incident_diagnostics(since_hours=2):
    """Fixed loopback reads and bounded categorized journals; no raw log export."""
    if type(since_hours) is not int or not 1 <= since_hours <= 48:
        raise ValueError("Incident window must be 1 through 48 hours")
    now = datetime.now(UTC)
    since = now - timedelta(hours=since_hours)
    result = {"since": since.isoformat(), "until": now.isoformat(), "http": {}, "units": {}}
    for port in (8084, 8124, 8126):
        item = {"observed_at": datetime.now(UTC).isoformat()}
        try:
            try:
                response = urlopen(f"http://127.0.0.1:{port}/health", timeout=5)
            except HTTPError as error:
                response = error
            with response:
                item["http_status"] = response.status
                item["content_type"] = response.headers.get("Content-Type")
                body = json.load(response)
                # These fixed health routes contain no credentials. Still allowlist
                # values rather than exporting an unexpected proxy/error body.
                item["body"] = {
                    key: value for key, value in body.items()
                    if (key == "status" and value in {"UP", "DOWN", "healthy", "unhealthy", "unknown"})
                    or (key in {"pending", "delivery_errors", "oldest_pending_seconds", "queue_used"}
                        and type(value) in {int, float})
                }
        except (OSError, ValueError, TypeError, AttributeError) as error:
            item["error_type"] = type(error).__name__
        result["http"][str(port)] = item
    for unit in ("gatus.service", "gatus-email.service", "home-assistant.service", "hass-health-http.service", "homebridge.service"):
        properties = "ActiveState,SubState,MainPID,NRestarts,ActiveEnterTimestamp,ExecMainStartTimestamp,ExecMainStartTimestampMonotonic,ExecReload"
        command = subprocess.run(["systemctl", "show", unit, "--property=" + properties],
                                 check=True, capture_output=True, text=True, timeout=5)
        metadata = dict(line.split("=", 1) for line in command.stdout.splitlines() if "=" in line)
        reload_command = metadata.pop("ExecReload", "")
        metadata["reload_sends_sighup"] = bool(re.search(r"\bkill\s+-HUP\b", reload_command))
        pid = metadata.get("MainPID", "0")
        if pid.isdecimal() and int(pid) > 0:
            try:
                metadata["executable"] = str(Path(f"/proc/{pid}/exe").resolve(strict=True))
            except OSError:
                metadata["executable"] = "unavailable"
        result["units"][unit] = metadata
    listeners = subprocess.run(["ss", "-H", "-ltnp", "sport = :8084"],
                               check=True, capture_output=True, text=True, timeout=5)
    result["gatus_listener_processes"] = [
        {"name": name, "pid": int(pid)}
        for name, pid in re.findall(r'\("([A-Za-z0-9_-]+)",pid=(\d+),', listeners.stdout)
    ]
    result["homebridge_listeners"] = {}
    for port in (51826, 8581):
        listeners = subprocess.run(["ss", "-H", "-ltnp", f"sport = :{port}"],
                                   check=True, capture_output=True, text=True, timeout=5)
        result["homebridge_listeners"][str(port)] = [
            {"name": name, "pid": int(pid)}
            for name, pid in re.findall(r'\("([A-Za-z0-9_-]+)",pid=(\d+),', listeners.stdout)
        ]
    saved_addresses = {}
    for domain in ("roomba", "brother"):
        saved_addresses[domain], result[f"{domain}_network"] = integration_network_snapshot(domain)
    # journalctl -u includes both _SYSTEMD_UNIT output and PID 1 UNIT records.
    records = subprocess.run(
        ["journalctl", "-u", "home-assistant.service", "-u", "gatus.service", "-u", "gatus-email.service",
         "-u", "homebridge.service", "-u", "nixos-upgrade.service", "-u", "systemd-oomd.service",
         "--since", since.isoformat(), "--until", now.isoformat(), "--all", "-o", "json", "--no-pager"],
        check=True, capture_output=True, text=True, timeout=20,
    )
    events, retained, nontext = [], Counter(), 0
    signatures = {
        "timeout": r"timed? out|timeout", "connection_refused": r"connection refused|connectionrefusederror",
        "connection_failed": r"connect call failed|cannot connect|failed to connect",
        "connection_lost": r"connection.*(?:reset|closed|broken)|network.*unreachable",
        "authentication": r"unauthori[sz]ed|authentication|invalid.auth|forbidden",
        "missing_dependency": r"no module named|modulenotfounderror|importerror|cannot import name",
        "bluetooth": r"org\.bluez|bluetooth|dbus", "setup_retry": r"not ready yet|setup_retry|configentrynotready",
        "setup_error": r"error setting up|setup failed|setup_error",
        "delivery_error": r"email delivery:|receiver rejected pending transition",
        "service_reload": r"\bReload(?:ing|ed)\b",
        "service_start": r"\bStart(?:ing|ed)\b",
        "service_stop": r"\bStopp?(?:ing|ed)\b|Deactivated successfully",
        "process_exit": r"Main process exited|Failed with result|Scheduled restart job|Failed to start",
        "homebridge_listening": r"Homebridge.*running on port",
        "address_in_use": r"EADDRINUSE|address already in use",
        "dependency_missing": r"Cannot find module|ERR_MODULE_NOT_FOUND|ENOENT",
        "homebridge_error": r"error|fatal|crash|failed",
        "oom": r"out of memory|oom.kill|killed process",
    }
    # Never export arbitrary exception names, error arguments or logger suffixes.
    exception_classes = {
        "OSError", "TimeoutError", "ConnectionError",
        "ConnectionRefusedError", "ConnectionResetError", "ConnectionAbortedError",
        "BrokenPipeError", "PermissionError", "ModuleNotFoundError", "ImportError",
        "ValueError", "TypeError", "RuntimeError", "KeyError", "AttributeError",
        "JSONDecodeError", "SSLError", "ClientConnectorError", "ClientConnectionError",
        "ConfigEntryNotReady", "ConfigEntryAuthFailed", "CannotConnect", "RoombaConnectionError", "RoombaError",
    }
    error_codes = {"ECONNREFUSED", "ECONNRESET", "ETIMEDOUT", "EHOSTUNREACH",
                   "ENETUNREACH", "EACCES", "EPERM", "EAI_AGAIN", "EAI_NONAME"}
    # NUC is Linux. Normalize only these known errno values, not arbitrary numbers.
    errno_codes = {"1": "EPERM", "13": "EACCES", "101": "ENETUNREACH", "104": "ECONNRESET",
                   "110": "ETIMEDOUT", "111": "ECONNREFUSED", "113": "EHOSTUNREACH"}
    component_domains = {"roomba", "brother", "matter", "homekit_controller", "bluetooth", "zha",
                         "backup", "automation", "script"}
    service_results = {"success", "exit-code", "signal", "core-dump", "watchdog",
                       "timeout", "oom-kill", "resources", "protocol", "start-limit-hit"}
    exit_codes = {"exited", "killed", "dumped"}
    exit_signals = {"HUP", "INT", "QUIT", "ILL", "ABRT", "BUS", "FPE", "KILL",
                    "SEGV", "PIPE", "ALRM", "TERM", "XCPU", "XFSZ", "SYS"}
    kernel = subprocess.run(
        ["journalctl", "-k", "--since", since.isoformat(), "--until", now.isoformat(),
         "--all", "-o", "json", "--no-pager"],
        check=True, capture_output=True, text=True, timeout=20,
    )
    for line in (records.stdout + kernel.stdout).splitlines():
        record = json.loads(line)
        is_manager = record.get("_PID") == "1"
        unit = record.get("UNIT") if is_manager else record.get("_SYSTEMD_UNIT")
        is_kernel = record.get("_TRANSPORT") == "kernel"
        if is_kernel:
            unit = "kernel"
        if unit not in {"home-assistant.service", "gatus.service", "gatus-email.service",
                        "homebridge.service", "nixos-upgrade.service", "systemd-oomd.service", "kernel"}:
            continue
        retained[unit] += 1
        message = record.get("MESSAGE", "")
        if isinstance(message, list) and all(type(byte) is int and 0 <= byte <= 255 for byte in message):
            message = bytes(message).decode("utf-8", errors="replace")
        if not isinstance(message, str):
            nontext += 1
            continue
        categories = [code for code, pattern in signatures.items() if re.search(pattern, message, re.I)
                      and (not is_kernel or code == "oom")
                      and (code not in {"homebridge_listening", "homebridge_error", "address_in_use", "dependency_missing"}
                           or unit == "homebridge.service")
                      and (not (code.startswith("service_") or code == "process_exit") or is_manager)]
        if is_manager and any(isinstance(record.get(field), str) and record[field] in allowed
                              for field, allowed in (("RESULT", service_results),
                                                     ("SERVICE_RESULT", service_results),
                                                     ("EXIT_CODE", exit_codes))):
            categories.append("service_result")
        roomba_scope = None
        if unit == "home-assistant.service" and not is_manager:
            # A name containing "roomba" in an unrelated integration is not attribution.
            integration = bool(re.search(r"\[homeassistant\.components\.roomba(?:[.\]])|"
                                         r"\[homeassistant\.config_entries\].*(?:for roomba\b|Setup of roomba\b)", message))
            library = bool(re.search(r"\[roombapy(?:[.\]])", message))
            if integration or library:
                roomba_scope = "integration_wide" if integration else "library_not_entry_specific"
                categories.append("roomba_log")
        if unit == "homebridge.service":
            names = re.findall(r"\((Homebridge [A-Fa-f0-9]{4})\).*running on port (\d+)", message)
            if names:
                result.setdefault("homebridge_advertisements", []).extend(
                    {"name": name, "port": int(port)} for name, port in names
                )
        if not categories:
            continue
        matched_codes = {code for code in error_codes if re.search(r"\b" + code + r"\b", message)}
        matched_codes.update(errno_codes[value] for value in re.findall(r"\[Errno ([0-9]{1,3})\]", message)
                             if value in errno_codes)
        event = {
            "observed_at": datetime.fromtimestamp(int(record["__REALTIME_TIMESTAMP"]) / 1_000_000, UTC).isoformat(),
            "unit": unit, "categories": categories,
            "component_domains": sorted(component_domains.intersection(re.findall(r"homeassistant\.components\.([a-z0-9_]+)", message))),
            "exception_classes": sorted(name for name in exception_classes if re.search(r"\b" + name + r"\b", message)),
            "error_codes": sorted(matched_codes),
        }
        if roomba_scope:
            event["roomba_scope"] = roomba_scope
            # This is a match to today's saved address, not historical ownership
            # or proof of which entry emitted an integration/library-wide log.
            event["current_saved_address_matches"] = sorted(
                entry_id for address, entry_ids in saved_addresses["roomba"].items()
                if re.search(r"(?<![\d.])" + re.escape(address) + r"(?![\d.])", message)
                for entry_id in entry_ids
            )
        if unit == "home-assistant.service" and not is_manager and re.search(
            r"\[homeassistant\.components\.brother(?:[.\]])|"
            r"\[homeassistant\.config_entries\].*(?:for brother\b|Setup of brother\b)", message
        ):
            event["brother_scope"] = "integration_wide"
            event["current_saved_address_matches"] = sorted(
                entry_id for address, entry_ids in saved_addresses["brother"].items()
                if re.search(r"(?<![\d.])" + re.escape(address) + r"(?![\d.])", message)
                for entry_id in entry_ids
            )
        if is_manager:
            lifecycle = {}
            for field, allowed in (("RESULT", service_results), ("SERVICE_RESULT", service_results),
                                   ("JOB_RESULT", {"done", "failed", "dependency", "timeout", "canceled", "skipped"}),
                                   ("EXIT_CODE", exit_codes)):
                value = record.get(field)
                if isinstance(value, str) and value in allowed:
                    lifecycle[field.lower()] = value
            # systemd versions also put these fields only in MESSAGE. Extract
            # known values, never the surrounding service description or reason.
            result_match = re.search(r"Failed with result '([^']+)'", message)
            if result_match and result_match[1] in service_results:
                lifecycle.setdefault("service_result", result_match[1])
            code_match = re.search(r"\bcode=(exited|killed|dumped)\b", message)
            if code_match:
                lifecycle.setdefault("exit_code", code_match[1])
            status_match = re.search(r"\bstatus=([0-9]{1,3}|[A-Z]+)\b", message)
            status = record.get("EXIT_STATUS", status_match[1] if status_match else None)
            if isinstance(status, str) and status.isascii() and status.isdecimal() and 0 <= int(status) <= 255:
                lifecycle["exit_status"] = int(status)
            elif isinstance(status, str) and status.removeprefix("SIG") in exit_signals:
                lifecycle["exit_signal"] = status.removeprefix("SIG")
            event["lifecycle"] = lifecycle
        events.append(event)
    # hb-service redirects both its own and its child process output here,
    # rather than to journald. Never read its config, pairing or startup files.
    log_summary = {"byte_limit": 65536}
    try:
        with Path("/var/lib/homebridge/homebridge.log").open("rb") as stream:
            size = stream.seek(0, os.SEEK_END)
            stream.seek(max(0, size - 65536))
            tail = stream.read(65536).decode("utf-8", errors="replace")
            if size > 65536:
                tail = tail.partition("\n")[2]
            log_summary["modified_at"] = datetime.fromtimestamp(os.fstat(stream.fileno()).st_mtime, UTC).isoformat()
        tail = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", tail)
        log_summary["exception_classes"] = sorted(set(re.findall(
            r"\b(Error|TypeError|RangeError|ReferenceError|SyntaxError|AssertionError)\b", tail)))
        codes = {"EACCES", "EPERM", "EADDRINUSE", "EADDRNOTAVAIL", "ENOTFOUND", "ENOENT",
                 "ENETUNREACH", "EHOSTUNREACH", "ECONNREFUSED", "ERR_REQUIRE_ESM", "ERR_ASSERTION",
                 "MODULE_NOT_FOUND", "ERR_MODULE_NOT_FOUND", "ERR_INVALID_ARG_TYPE", "ERR_SOCKET_BAD_PORT",
                 "ERR_SOCKET_DGRAM_NOT_RUNNING", "EAI_AGAIN", "EAI_NONAME", "EAFNOSUPPORT", "EPROTONOSUPPORT",
                 "ENODEV", "ENETDOWN", "ECONNRESET", "ETIMEDOUT"}
        log_summary["error_codes"] = sorted(code for code in codes if re.search(r"\b" + code + r"\b", tail))
        log_summary["package_frames"] = [
            {"path": path, "line": int(line), "column": int(column)}
            for path, line, column in re.findall(
                r"(/nix/store/[a-z0-9]{32}-homebridge[^\s():]+):(\d+):(\d+)", tail)[-20:]
        ]
        log_summary["advertised_ports"] = [int(port) for port in re.findall(r"\brunning on port (\d{1,5})", tail)[-10:]]
        log_summary["child_exit_codes"] = re.findall(r"Homebridge process ended\. Code: (null|\d+), signal: (null|SIG[A-Z0-9]+)\.", tail)[-10:]
        patterns = {
            "homebridge_missing": r"Could not find Homebridge|Cannot find.*homebridge",
            "module_missing": r"Cannot find module|MODULE_NOT_FOUND|ERR_MODULE_NOT_FOUND",
            "node_incompatible": r"unsupported.*node|node.*not supported|EBADENGINE|NODE_MODULE_VERSION",
            "permission_denied": r"EACCES|EPERM|permission denied",
            "address_in_use": r"EADDRINUSE|address already in use",
            "invalid_config": r"invalid.*config|config.*invalid|SyntaxError|error.*parsing",
            "child_exit": r"Homebridge.*(?:exited|exit code|not running|process ended)",
            "bridge_listening": r"Homebridge.*running on port",
            "startup_error": r"error|fatal|crash|failed",
        }
        log_summary["categories"] = {code: len(re.findall(pattern, tail, re.I))
                                     for code, pattern in patterns.items() if re.search(pattern, tail, re.I)}
        log_summary["advertisements"] = [
            {"name": name, "port": int(port)}
            for name, port in re.findall(r"\((Homebridge [A-Fa-f0-9]{4})\).*running on port (\d+)", tail)[-10:]
        ]
        log_summary["package_paths"] = sorted(set(re.findall(
            r"/nix/store/[a-z0-9]{32}-(?:homebridge|nodejs)[A-Za-z0-9._+-]*", tail)))[:10]
        log_summary["coverage"] = "Bounded log tail; category counts are not time-windowed or proof of health. No raw messages, addresses, pairing payloads or credentials exported."
    except OSError as error:
        log_summary["error_type"] = type(error).__name__
    result["homebridge_log"] = log_summary
    # Keep focused evidence even when unrelated recurring errors fill the general tail.
    focused = [event for event in events if "roomba_scope" in event or "brother_scope" in event
               or (event["unit"] == "home-assistant.service" and "lifecycle" in event)]
    result["journal"] = {"retained_records": dict(retained), "nontext_omissions": nontext,
                         "matched_records": len(events), "events": events[-300:],
                         "events_not_exported": max(0, len(events) - 300),
                         "ha_lifecycle_and_roomba_events": focused[-300:],
                         "ha_focused_events_not_exported": max(0, len(focused) - 300),
                         "coverage": "Categorized retained messages only; raw reasons, addresses, titles and credentials never exported. Roomba integration/library scope does not identify an entry. Separate traceback records are not associated. No matching event is not proof of health."}
    return result


def roomba_discovery():
    """Send one standard discovery query; compare identities only on-host."""
    with Path("/var/lib/hass/.storage/core.config_entries").open() as source:
        entries = [entry for entry in json.load(source)["data"]["entries"]
                   if entry["domain"] == "roomba" and not entry.get("disabled_by")
                   and entry.get("source") != "ignore"]
    matched = {entry["entry_id"]: set() for entry in entries}
    received = 0
    # Same query/port as roombapy.discovery. No MQTT connection, password
    # request, service call or config-entry update. Do not reuse a busy port.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        probe.bind(("0.0.0.0", 5678))
        deadline = time.monotonic() + 5
        probe.sendto(b"irobotmcs", ("255.255.255.255", 5678))
        while received < 128:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            probe.settimeout(remaining)
            try:
                payload, peer = probe.recvfrom(8192)
            except TimeoutError:
                break
            received += 1
            try:
                reply = json.loads(payload)
                address = ipaddress.ip_address(peer[0])
            except (ValueError, UnicodeError):
                continue
            if not isinstance(reply, dict) or not isinstance(reply.get("hostname"), str):
                continue
            if address.version != 4 or not any(address in ipaddress.ip_network(cidr)
                    for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
                continue
            for entry in entries:
                identity = entry.get("unique_id")
                if isinstance(identity, str) and identity and reply["hostname"].lower() in {
                    f"{prefix}-{identity}".lower() for prefix in ("irobot", "roomba")
                }:
                    matched[entry["entry_id"]].add(str(address))
    return {
        "schema_version": 1, "observed_at": datetime.now(UTC).isoformat(), "status": "ok",
        "datagrams_received": received, "response_limit_reached": received == 128,
        "entries": [{
            "entry_id": entry["entry_id"],
            "has_saved_identity": isinstance(entry.get("unique_id"), str) and bool(entry["unique_id"]),
            "identity_matched": bool(matched[entry["entry_id"]]),
            "at_saved_address": entry["data"].get("host") in matched[entry["entry_id"]],
            "other_private_address_present": bool(matched[entry["entry_id"]] - {entry["data"].get("host")}),
        } for entry in entries],
        "coverage": "One UDP irobotmcs broadcast on port 5678, at most five seconds and 128 datagrams. Matches use unauthenticated advertised robot identities and packet source addresses, not proof of device ownership or MQTT access. Missing replies do not prove a robot is offline. No configuration writes, reloads, password requests or printer queries. Addresses, names, identifiers and reply contents stay on-host.",
    }


def inspect(args):
    if args.action == "setup":
        if not args.token_file.read_text().strip():
            raise ValueError("Missing HA credential")
        with urlopen(args.gatus_url + "/health", timeout=10) as response:
            if response.status != 200:
                raise ValueError("Gatus unavailable")
        args.ready_file.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
        args.ready_file.touch(mode=0o644)
        return {"backend": "gatus", "provisioned": True}

    cutoff = datetime.now(UTC) - timedelta(hours=args.since_hours)
    endpoint = fetch(args.gatus_url + ENDPOINT)
    probes = sorted(
        ({key: probe[key] for key in ("timestamp", "success")} for probe in endpoint["results"]),
        key=lambda probe: probe["timestamp"],
    )
    journal = subprocess.run(
        ["journalctl", "-u", "hass-health.service", "--since", (cutoff - timedelta(seconds=MAX_AGE)).isoformat(), "-o", "cat", "--no-pager"],
        check=True, capture_output=True, text=True, timeout=20,
    )
    reports, samples = [], []
    for line in journal.stdout.splitlines():
        if not line.startswith("{"):
            continue
        item = json.loads(line)
        if item.get("schema_version") != 1 or "observed_at" not in item:
            continue
        if item.get("kind") == "ha_monitor_sample":
            samples.append(item)
        elif "checks" in item and "status" in item:
            reports.append(item)
    reports.sort(key=lambda item: item["observed_at"])
    samples.sort(key=lambda item: item["observed_at"])
    recent_reports = [item for item in reports if timestamp(item["observed_at"]) >= cutoff]
    entity_failures = [
        {"observed_at": item["observed_at"], "entity_id": failure["entity_id"], "state": failure["state"]}
        for item in recent_reports
        for failure in item["checks"].get("critical_entities", {}).get("failures", [])
        if failure.get("entity_id") in CRITICAL_ENTITIES and failure.get("state") in {"missing", "unknown", "unavailable"}
    ]
    alert_journal = subprocess.run(
        ["journalctl", "-u", "gatus-email.service", "-u", "gatus.service", "--since", cutoff.isoformat(), "-o", "json", "--no-pager"],
        check=True, capture_output=True, text=True, timeout=20,
    )
    alert_records = Counter()
    alert_errors = []
    for line in alert_journal.stdout.splitlines():
        record = json.loads(line)
        unit = record.get("_SYSTEMD_UNIT")
        if unit not in {"gatus-email.service", "gatus.service"}:
            continue
        alert_records[unit] += 1
        message = record.get("MESSAGE", "")
        if not isinstance(message, str):
            continue
        category = None
        if unit == "gatus-email.service" and message.startswith("Email delivery: "):
            error = message.removeprefix("Email delivery: ")
            category = error if re.fullmatch(r"email-http-[0-9]{3}|email-network-or-response|email-invalid-receipt", error) else "unclassified_email_error"
        elif unit == "gatus.service" and "Receiver rejected pending transition" in message and "endpoint=smart-home_home-assistant-runtime route=gatus-email" in message:
            category = "producer_receiver_rejected"
        if category:
            alert_errors.append({
                "observed_at": datetime.fromtimestamp(int(record["__REALTIME_TIMESTAMP"]) / 1_000_000, UTC).isoformat(),
                "category": category,
            })
    probes_in_window = [probe for probe in probes if timestamp(probe["timestamp"]) >= cutoff]
    correlation = Counter()
    observed_samples = set()
    for probe in probes_in_window:
        preceding = [item for item in samples if 0 <= (timestamp(probe["timestamp"]) - timestamp(item["observed_at"])).total_seconds() <= MAX_AGE]
        state = "stale_or_missing_sample"
        if preceding:
            sample = preceding[-1]
            observed_samples.add(sample["observed_at"])
            matching = [item for item in reports if 0 <= (timestamp(sample["observed_at"]) - timestamp(item["observed_at"])).total_seconds() <= 90]
            if sample["service_result"] in ("timeout", "signal", "core-dump", "resources"):
                state = sample["service_result"]
            else:
                state = matching[-1]["status"] if matching else "no_ha_report"
        correlation[f"{'success' if probe['success'] else 'failure'}_{state}"] += 1
    recent_samples = [item for item in samples if timestamp(item["observed_at"]) >= cutoff]
    failed_samples = [item for item in recent_samples if not item["success"]]
    fresh_cutoff = datetime.now(UTC) - timedelta(seconds=MAX_AGE)
    active = lambda unit: subprocess.run(["systemctl", "is-active", "--quiet", unit], check=False, timeout=10).returncode == 0
    try:
        try:
            response = urlopen(f"http://127.0.0.1:{args.port}/health", timeout=10)
        except HTTPError as error:
            response = error
        with response:
            served_status = json.load(response).get("status")
            local_http = {
                "http_status": response.status,
                "status": served_status if served_status in ("healthy", "unhealthy", "unknown") else "invalid",
            }
    except (OSError, ValueError, TypeError, AttributeError) as error:
        local_http = {"error_type": type(error).__name__}
    observed_at = datetime.now(UTC)
    probe_times = [timestamp(probe["timestamp"]) for probe in probes_in_window]
    gaps = [(after - before).total_seconds() for before, after in zip(probe_times, probe_times[1:])]
    leading_gap = (probe_times[0] - cutoff).total_seconds() if probe_times else None
    trailing_gap = (observed_at - probe_times[-1]).total_seconds() if probe_times else None
    return {
        "observed_at": observed_at.isoformat(),
        "backend": "gatus",
        "provisioned": args.ready_file.is_file(),
        "timer_active": active("hass-health.timer"),
        "status_server_active": active("hass-health-http.service"),
        "local_status": read_status(args.status_file),
        "local_http": local_http,
        "isolated_status_directory": args.status_file.resolve().is_relative_to("/run/private"),
        "probes": probes_in_window,
        "events": [{key: event[key] for key in ("timestamp", "type")} for event in endpoint.get("events", []) if timestamp(event["timestamp"]) >= cutoff],
        "oldest_available_probe": probes[0]["timestamp"] if probes else None,
        "probe_coverage": {
            "since": cutoff.isoformat(),
            "until": observed_at.isoformat(),
            "probes": len(probe_times),
            "complete": bool(probe_times) and 0 <= leading_gap <= 90 and 0 <= trailing_gap <= 90 and all(gap <= 90 for gap in gaps),
            "leading_gap_seconds": leading_gap,
            "trailing_gap_seconds": trailing_gap,
            "longest_gap_seconds": max(gaps, default=None),
            "gaps_over_90_seconds": sum(gap > 90 for gap in gaps),
        },
        "probe_report_correlation": dict(correlation),
        # A failure at the end of the window may not have been probed yet.
        "failed_samples_not_observed": sum(item["observed_at"] not in observed_samples for item in failed_samples),
        "critical_entity_failures": entity_failures[:100],
        "critical_entity_failures_not_exported": max(0, len(entity_failures) - 100),
        "alert_journal": {
            "retained_records": dict(alert_records),
            "errors": alert_errors[:100],
            "errors_not_exported": max(0, len(alert_errors) - 100),
            "provider_receipts": "unavailable: production receiver logs errors, not successful provider receipts; absence of errors is not delivery proof",
        },
        "journal": {
            "reports": len(recent_reports),
            "first_observed_at": recent_reports[0]["observed_at"] if recent_reports else None,
            "statuses": dict(Counter(item["status"] for item in recent_reports)),
            "failing_checks": dict(Counter(name for item in recent_reports for name, check in item["checks"].items() if check["status"] != "healthy")),
            "last_observed_at": recent_reports[-1]["observed_at"] if recent_reports else None,
            "last_status": recent_reports[-1]["status"] if recent_reports else None,
            "samples": len(recent_samples),
            "service_results": dict(Counter(item["service_result"] for item in recent_samples)),
            "fresh_successful_samples": sum(item["success"] and timestamp(item["observed_at"]) >= fresh_cutoff for item in recent_samples),
            "fresh_healthy_reports": sum(item["status"] == "healthy" and timestamp(item["observed_at"]) >= fresh_cutoff for item in recent_reports),
        },
        "coverage": "Gatus probe coverage uses a 90-second gap allowance for the one-minute endpoint; it is not continuous observation. Journal counts cover retained reports only, not guaranteed retention. Physical outcomes, restic freshness, notification configuration and alert delivery are not checked.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("setup", "status", "incident", "roomba-discovery", "publish", "serve", "baseline", "compare"))
    parser.add_argument("--gatus-url", default="http://127.0.0.1:8084")
    parser.add_argument("--token-file", type=Path, default=Path("/run/agenix/ha-service-token"))
    parser.add_argument("--ready-file", type=Path, default=READY)
    parser.add_argument("--status-file", type=Path, default=STATUS)
    parser.add_argument("--port", type=int, default=8124)
    parser.add_argument("--since-hours", type=int, choices=range(1, 49), default=2)
    parser.add_argument("--require-live", action="store_true")
    parser.add_argument("--baseline", default="", help="compare only. Base64 output of an earlier baseline run; empty accepts no failures.")
    args = parser.parse_args()
    if args.action != "incident" and args.since_hours > 24:
        parser.error("--since-hours above 24 is only supported for incident")
    try:
        if args.action == "serve":
            serve(args)
            return 0
        if args.action == "incident":
            result = incident_diagnostics(args.since_hours)
        elif args.action == "roomba-discovery":
            result = roomba_discovery()
        elif args.action in ("baseline", "compare"):
            result = baseline(args) if args.action == "baseline" else compare(args)
        else:
            result = publish(args) if args.action == "publish" else inspect(args)
        print(json.dumps(result, sort_keys=True))
        if args.action == "compare":
            return 0 if result["passed"] else 1
        if args.require_live:
            cutoff = datetime.now(UTC) - timedelta(minutes=5)
            return 0 if (
                args.action == "status"
                and result["provisioned"]
                and result["timer_active"]
                and result["status_server_active"]
                and result["local_status"]["status"] == "healthy"
                and result["local_http"] == {"http_status": 200, "status": "healthy"}
                and len(result["probes"]) >= 2
                and all(probe["success"] and timestamp(probe["timestamp"]) >= cutoff for probe in result["probes"][-2:])
                and result["journal"]["fresh_successful_samples"] >= 2
                and result["journal"]["fresh_healthy_reports"] >= 2
                and result["journal"]["last_status"] == "healthy"
                and timestamp(result["journal"]["last_observed_at"]) >= cutoff
            ) else 1
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        # Never echo response bodies, exception messages, credentials or journal lines.
        if isinstance(error, HTTPError):
            error.close()
        print(json.dumps({"status": "unknown", "error_type": type(error).__name__, "http_status": error.code if isinstance(error, HTTPError) else None}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
