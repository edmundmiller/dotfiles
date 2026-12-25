"""Exercise the incident CLI with synthetic journal evidence, without host access."""

import base64
from contextlib import redirect_stderr, redirect_stdout
from datetime import UTC, datetime, timedelta
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch


SOURCE = (Path(sys.argv.pop(1)) if len(sys.argv) > 1
          else Path(__file__).resolve().parents[1] / "monitor-gatus.py")
SPEC = importlib.util.spec_from_file_location("monitor_gatus_incident", SOURCE)
MONITOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MONITOR)
PRIVATE = "PrivateSentinel"
ENTRY = "SyntheticEntryIdentifier"
NOW = datetime(2026, 12, 4, tzinfo=UTC)


class FrozenDatetime(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW


class IncidentContractTest(unittest.TestCase):
    def test_bounded_read_only_incident_preserves_scope_lifecycle_and_privacy(self):
        def record(message, second, manager=False, **fields):
            observed = datetime(2026, 12, 3, 13, 38, 52, tzinfo=UTC) + timedelta(seconds=second)
            return {
                "__REALTIME_TIMESTAMP": str(int(observed.timestamp() * 1_000_000)),
                "_PID": "1" if manager else "333",
                "_SYSTEMD_UNIT": "init.scope" if manager else "home-assistant.service",
                **({"UNIT": "home-assistant.service"} if manager else {}),
                "MESSAGE": message + f" {PRIVATE} 192.0.2.42 token={PRIVATE} pairing=123-45-678",
                **fields,
            }

        logs = [
            record("Stopping Home Assistant...", 0, manager=True),
            record("Stopped Home Assistant.", 1, manager=True, RESULT="success"),
            record("Starting Home Assistant...", 2, manager=True),
            record("Started Home Assistant.", 28, manager=True, JOB_RESULT="done"),
            record(f"[homeassistant.config_entries] Error setting up entry {PRIVATE} for roomba "
                   f"({ENTRY}): setup_retry ConfigEntryNotReady: {PRIVATE}", 29),
            record(f"[homeassistant.components.roomba.coordinator] ConnectionRefusedError: "
                   f"[Errno 111] [Errno 987] {PRIVATE}Error({PRIVATE})", 30),
            record("[roombapy.remote_client] TimeoutError: ETIMEDOUT", 31),
            record(f"[homeassistant.config_entries] Error setting up entry roomba {PRIVATE} for matter: "
                   "not ready yet ConnectionRefusedError", 32),
            record(f"[homeassistant.components.{PRIVATE.lower()}] setup_retry {PRIVATE}Error", 33),
            record("[homeassistant.components.roomba] Started Main process exited setup_retry", 34),
            record("home-assistant.service: Main process exited, code=killed, status=9/KILL", 35,
                   manager=True, EXIT_CODE="killed", EXIT_STATUS="9", SERVICE_RESULT="oom-kill"),
            record("home-assistant.service: Failed with result 'exit-code'.", 36, manager=True),
            record("home-assistant.service: Main process exited, code=exited, status=1/FAILURE", 37,
                   manager=True),
            record("home-assistant.service: Main process exited, code=dumped, status=SEGV", 38,
                   manager=True),
            record("home-assistant.service: Failed with result 'unknown'.", 39, manager=True,
                   RESULT=PRIVATE, SERVICE_RESULT=PRIVATE, JOB_RESULT=PRIVATE,
                   EXIT_CODE=PRIVATE, EXIT_STATUS=PRIVATE),
            record("A process of this unit has been killed by the OOM killer.", 40, manager=True),
            record("structured lifecycle only", 41, manager=True, RESULT="signal"),
            record("unrelated", 42, UNIT="home-assistant.service", _SYSTEMD_UNIT="unrelated.service"),
            record("nontext", 43, MESSAGE={"secret": PRIVATE}),
        ]
        kernel = [
            record("Out of memory: Killed process 333 (hass)", 44, _TRANSPORT="kernel"),
            record("Started private unrelated hardware", 45, _TRANSPORT="kernel"),
        ]
        # Exercise journald's byte-array MESSAGE decoding too.
        logs[6]["MESSAGE"] = list(logs[6]["MESSAGE"].encode())
        commands, urls = [], []

        def command(argv, **kwargs):
            commands.append(argv)
            self.assertNotIn("shell", kwargs)
            self.assertTrue(kwargs["check"])
            self.assertLessEqual(kwargs["timeout"], 20)
            if argv[:2] == ["systemctl", "show"]:
                output = "ActiveState=active\nMainPID=0\nNRestarts=0\n"
            elif argv[0] == "ss":
                output = ""
            else:
                self.assertEqual(argv[0], "journalctl")
                self.assertIn("--until", argv)
                self.assertEqual(argv[argv.index("--until") + 1], NOW.isoformat())
                self.assertIn("--no-pager", argv)
                if "-k" in argv:
                    selected = kernel
                else:
                    # -u selects app _SYSTEMD_UNIT and systemd manager UNIT logs.
                    units = {argv[index + 1] for index, value in enumerate(argv) if value == "-u"}
                    self.assertIn("home-assistant.service", units)
                    self.assertIn("systemd-oomd.service", units)
                    selected = [item for item in logs if item.get("UNIT") in units
                                or item.get("_SYSTEMD_UNIT") in units]
                since = datetime.fromisoformat(argv[argv.index("--since") + 1])
                selected = [item for item in selected
                            if since.timestamp() * 1_000_000 <= int(item["__REALTIME_TIMESTAMP"])
                            <= NOW.timestamp() * 1_000_000]
                output = "".join(json.dumps(item) + "\n" for item in selected)
            return subprocess.CompletedProcess(argv, 0, stdout=output)

        def health(url, **kwargs):
            urls.append(url)
            self.assertIn(url, {f"http://127.0.0.1:{port}/health" for port in (8084, 8124, 8126)})
            self.assertEqual(kwargs, {"timeout": 5})
            response = io.StringIO(json.dumps({"status": "UP", "private": PRIVATE}))
            response.status, response.headers = 200, {"Content-Type": "application/json"}
            return response

        def invoke(*args):
            output = io.StringIO()
            with patch.object(sys, "argv", [str(SOURCE), *args]), redirect_stdout(output):
                self.assertEqual(MONITOR.main(), 0, output.getvalue())
            exported = output.getvalue()
            for secret in (PRIVATE, PRIVATE.lower(), ENTRY, "192.0.2.42", "123-45-678"):
                self.assertNotIn(secret, exported)
            return json.loads(exported)

        with patch.object(MONITOR, "datetime", FrozenDatetime), \
                patch.object(MONITOR.subprocess, "run", side_effect=command), \
                patch.object(MONITOR, "urlopen", side_effect=health), \
                patch.object(MONITOR.Path, "open", side_effect=FileNotFoundError):
            default = invoke("incident")
            self.assertEqual(datetime.fromisoformat(default["until"]) - datetime.fromisoformat(default["since"]),
                             timedelta(hours=2))
            self.assertEqual(default["journal"]["events"], [])
            for hours in (1, 24, 48):
                with self.subTest(hours=hours):
                    result = invoke("incident", "--since-hours", str(hours))
                    self.assertEqual(datetime.fromisoformat(result["until"]) - datetime.fromisoformat(result["since"]),
                                     timedelta(hours=hours))
                    for argv in commands[-2:]:
                        self.assertEqual(argv[argv.index("--since") + 1], result["since"])

            events = result["journal"]["events"]
            self.assertEqual(result["journal"]["nontext_omissions"], 1)
            self.assertEqual(len(events), 18)  # One nontext, two unrelated/non-OOM records omitted.
            self.assertEqual(events[0]["observed_at"], "2026-12-03T13:38:52+00:00")
            self.assertEqual(events[3]["observed_at"], "2026-12-03T13:39:20+00:00")
            self.assertIn("service_stop", events[0]["categories"])
            self.assertIn("service_start", events[3]["categories"])
            self.assertEqual(events[3]["lifecycle"], {"job_result": "done"})
            self.assertEqual(events[4]["roomba_scope"], "integration_wide")
            self.assertIn("setup_retry", events[4]["categories"])
            self.assertEqual(events[4]["exception_classes"], ["ConfigEntryNotReady"])
            self.assertEqual(events[5]["roomba_scope"], "integration_wide")
            self.assertEqual(events[5]["exception_classes"], ["ConnectionRefusedError"])
            self.assertEqual(events[5]["error_codes"], ["ECONNREFUSED"])
            self.assertEqual(events[6]["roomba_scope"], "library_not_entry_specific")
            self.assertIn("timeout", events[6]["categories"])
            self.assertEqual(events[6]["error_codes"], ["ETIMEDOUT"])
            self.assertNotIn("roomba_scope", events[7])
            self.assertEqual(events[8]["component_domains"], [])
            self.assertEqual(events[8]["exception_classes"], [])
            self.assertNotIn("service_start", events[9]["categories"])
            self.assertNotIn("process_exit", events[9]["categories"])
            self.assertEqual(events[10]["lifecycle"], {
                "exit_code": "killed", "exit_status": 9, "service_result": "oom-kill"})
            self.assertEqual(events[11]["lifecycle"], {"service_result": "exit-code"})
            self.assertEqual(events[12]["lifecycle"], {"exit_code": "exited", "exit_status": 1})
            self.assertEqual(events[13]["lifecycle"], {"exit_code": "dumped", "exit_signal": "SEGV"})
            self.assertEqual(events[14]["lifecycle"], {})
            self.assertIn("oom", events[15]["categories"])
            self.assertEqual(events[16]["lifecycle"], {"result": "signal"})
            self.assertEqual(events[17]["unit"], "kernel")
            self.assertEqual(events[17]["categories"], ["oom"])

            count = len(commands)
            for args in (("incident", "--since-hours", "0"), ("incident", "--since-hours", "49"),
                         ("incident", "--since-hours", "2.5"), ("incident", "--since-hours", "2; id"),
                         ("incident", "--since", "yesterday"), ("status", "--since-hours", "48")):
                with self.subTest(rejected=args), redirect_stderr(io.StringIO()), \
                        patch.object(sys, "argv", [str(SOURCE), *args]):
                    with self.assertRaises(SystemExit) as error:
                        MONITOR.main()
                    self.assertEqual(error.exception.code, 2)
            for invalid in (0, 49, 1.5, "48", True):
                with self.assertRaises(ValueError):
                    MONITOR.incident_diagnostics(invalid)
            self.assertEqual(len(commands), count)
            self.assertEqual(len(urls), 12)

            # Unrelated repeated errors must not hide the earlier HA restart.
            logs.extend(record("ConnectionRefusedError", second,
                               _SYSTEMD_UNIT="homebridge.service") for second in range(100, 500))
            crowded = invoke("incident", "--since-hours", "48")["journal"]
            self.assertEqual(len(crowded["events"]), 300)
            self.assertEqual(crowded["events_not_exported"], 118)
            focused = crowded["ha_lifecycle_and_roomba_events"]
            self.assertEqual(focused[0]["observed_at"], "2026-12-03T13:38:52+00:00")
            self.assertTrue(any("roomba_scope" in event for event in focused))
            self.assertEqual(crowded["ha_focused_events_not_exported"], 0)

    def test_incident_matches_saved_roomba_addresses_without_export_or_device_traffic(self):
        hosts = {"failed": "192.168.40.3", "loaded": "192.168.40.30"}
        entries = [{"entry_id": key, "domain": "roomba", "title": PRIVATE,
                    "data": {"host": host, "password": PRIVATE}}
                   for key, host in {**hosts, "alias": hosts["failed"],
                                     "hostname": PRIVATE, "loopback": "127.0.0.1",
                                     "public": "8.8.8.8", "unspecified": "0.0.0.0",
                                     "ipv6": "fd00::1", "injection": "192.168.40.3; id"}.items()]
        printer_host = "192.168.40.31"
        entries.append({"entry_id": "printer", "domain": "brother",
                        "data": {"host": printer_host, "password": PRIVATE}})
        entries.append({"domain": "other", "data": {"host": PRIVATE}})

        def storage(path, *args, **kwargs):
            if str(path) == "/var/lib/hass/.storage/core.config_entries":
                return io.StringIO(json.dumps({"data": {"entries": entries}}))
            raise FileNotFoundError

        def command(argv, **kwargs):
            self.assertNotIn("shell", kwargs)
            self.assertTrue(kwargs["check"])
            if argv[:2] == ["systemctl", "show"]:
                output = "MainPID=0\n"
            elif argv[0] == "ip":
                self.assertIn(argv[-1], [*hosts.values(), printer_host])
                if argv[:4] == ["ip", "-j", "route", "get"]:
                    output = json.dumps([{"dst": argv[-1], "dev": PRIVATE,
                                          "type": PRIVATE if argv[-1] == hosts["loaded"] else "unicast"}])
                else:
                    self.assertEqual(argv[:-1], ["ip", "-j", "neigh", "show", "to"])
                    output = json.dumps([{"dst": argv[-1], "lladdr": PRIVATE,
                                          "state": ["FAILED" if argv[-1] == hosts["failed"] else "REACHABLE", PRIVATE]}])
            elif argv[:3] == ["ss", "-Hun", "dst"]:
                self.assertEqual(argv[3:], [printer_host, "dport", "=", ":161"])
                output = f"ESTAB 0 0 192.168.40.1:43211 {printer_host}:161 {PRIVATE}\n"
            elif argv[:3] == ["ss", "-Htn", "dst"]:
                self.assertEqual(argv[4:], ["dport", "=", ":8883"])
                self.assertIn(argv[3], hosts.values())
                if argv[3] == hosts["failed"]:
                    raise subprocess.CalledProcessError(1, argv, stderr=PRIVATE)
                output = f"ESTAB 0 0 192.168.40.1:43210 {hosts['loaded']}:8883 {PRIVATE}\n{PRIVATE} secret\n"
            elif argv[0] == "ss" or "-k" in argv:
                output = ""
            else:
                self.assertEqual(argv[0], "journalctl")
                output = "".join(json.dumps({
                    "__REALTIME_TIMESTAMP": str(int(NOW.timestamp() * 1_000_000)),
                    "_SYSTEMD_UNIT": "home-assistant.service", "_PID": "333",
                    "MESSAGE": f"[roombapy.remote_client] OSError [Errno 113] ('{host}', 8883) {PRIVATE}",
                }) + "\n" for host in (hosts["loaded"], hosts["failed"], "192.168.40.300"))
                output += json.dumps({
                    "__REALTIME_TIMESTAMP": str(int(NOW.timestamp() * 1_000_000)),
                    "_SYSTEMD_UNIT": "home-assistant.service", "_PID": "333",
                    "MESSAGE": f"[homeassistant.components.brother] TimeoutError {printer_host} {PRIVATE}",
                }) + "\n"
            return subprocess.CompletedProcess(argv, 0, stdout=output)

        def health(*args, **kwargs):
            response = io.StringIO('{"status":"UP"}')
            response.status, response.headers = 200, {}
            return response

        output = io.StringIO()
        with patch.object(MONITOR, "datetime", FrozenDatetime), \
                patch.object(MONITOR.subprocess, "run", side_effect=command), \
                patch.object(MONITOR, "urlopen", side_effect=health), \
                patch.object(MONITOR.Path, "open", autospec=True, side_effect=storage), \
                patch.object(sys, "argv", [str(SOURCE), "incident"]), redirect_stdout(output):
            self.assertEqual(MONITOR.main(), 0)
        exported = output.getvalue()
        for secret in (PRIVATE, *hosts.values(), printer_host, "127.0.0.1", "8.8.8.8", "fd00::1", "password"):
            self.assertNotIn(secret, exported)
        report = json.loads(exported)
        saved = {entry["entry_id"]: entry for entry in report["roomba_network"]["entries"]}
        self.assertEqual(saved["failed"]["route"], [{"type": "unicast", "via_gateway": False}])
        self.assertEqual(saved["failed"]["neighbor"], ["FAILED"])
        self.assertEqual(saved["failed"]["mqtt_sockets"], {"error_type": "CalledProcessError"})
        self.assertEqual(saved["loaded"]["route"], [{"type": "unknown", "via_gateway": False}])
        self.assertEqual(saved["loaded"]["neighbor"], ["REACHABLE"])
        self.assertEqual(saved["loaded"]["mqtt_sockets"], ["ESTAB"])
        for key in ("hostname", "loopback", "public", "unspecified", "ipv6", "injection"):
            self.assertEqual(saved[key], {"entry_id": key, "saved_address_supported": False})
        self.assertEqual(report["brother_network"]["entries"], [{
            "entry_id": "printer", "saved_address_supported": True,
            "route": [{"type": "unicast", "via_gateway": False}],
            "neighbor": ["REACHABLE"], "snmp_sockets": ["ESTAB"],
        }])
        events = report["journal"]["events"]
        self.assertEqual([event["current_saved_address_matches"] for event in events],
                         [["loaded"], ["alias", "failed"], [], ["printer"]])
        self.assertTrue(all(event["roomba_scope"] == "library_not_entry_specific" for event in events[:-1]))
        self.assertEqual(events[-1]["brother_scope"], "integration_wide")
        self.assertEqual(events[-1]["component_domains"], ["brother"])
        self.assertEqual(report["journal"]["ha_lifecycle_and_roomba_events"][-1], events[-1])

    def test_roomba_discovery_matches_packet_sources_without_exporting_private_data(self):
        entries = [
            {"entry_id": name, "domain": "roomba", "unique_id": identity,
             "data": {"host": host, "password": PRIVATE}, **extra}
            for name, identity, host, extra in (
                ("same", "private-a", "192.168.40.10", {}),
                ("moved", "private-b", "192.168.40.20", {}),
                ("missing", "private-c", "192.168.40.30", {}),
                ("no-identity", None, "192.168.40.40", {}),
                ("disabled", "private-d", "192.168.40.50", {"disabled_by": "user"}),
            )
        ]
        entries.append({"domain": "brother", "data": {"password": PRIVATE}})

        def packet(hostname, source, claimed="192.168.40.20"):
            return (json.dumps({"hostname": hostname, "ip": claimed,
                                "password": PRIVATE, "robotname": PRIVATE}).encode(), (source, 5678))

        replies = [
            (b"irobotmcs", ("192.168.40.1", 5678)),
            (b"\xff", ("192.168.40.1", 5678)),
            (b"[]", ("192.168.40.1", 5678)),
            packet("Roomba-private-a", "192.168.40.10"),
            packet("iRobot-private-b", "192.168.40.21"),
            packet("iRobot-private-b", "192.168.40.21"),
            packet("Roomba-private-c", "8.8.8.8"),
            packet("Roomba-private-c", "127.0.0.1"),
            packet("Roomba-private-c", "fd00::1"),
            packet("Roomba-private-c-extra", "192.168.40.30"),
        ]
        output = io.StringIO()
        with patch.object(MONITOR.Path, "open", return_value=io.StringIO(json.dumps({"data": {"entries": entries}}))), \
                patch.object(MONITOR.socket, "socket") as socket_factory, \
                patch.object(sys, "argv", [str(SOURCE), "roomba-discovery"]), redirect_stdout(output):
            probe = socket_factory.return_value.__enter__.return_value
            probe.recvfrom.side_effect = [*replies, TimeoutError]
            self.assertEqual(MONITOR.main(), 0)
            # The only outgoing device protocol is the standard discovery query.
            probe.sendto.assert_called_once_with(b"irobotmcs", ("255.255.255.255", 5678))
            self.assertTrue(all(0 < call.args[0] <= 5 for call in probe.settimeout.call_args_list))
        exported = output.getvalue()
        for private in (PRIVATE, "private-a", "private-b", "private-c", "192.168.40.", "8.8.8.8", "fd00::1"):
            self.assertNotIn(private, exported)
        report = json.loads(exported)
        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["datagrams_received"], 10)
        self.assertFalse(report["response_limit_reached"])
        self.assertEqual(report["entries"], [
            {"entry_id": "same", "has_saved_identity": True, "identity_matched": True,
             "at_saved_address": True, "other_private_address_present": False},
            {"entry_id": "moved", "has_saved_identity": True, "identity_matched": True,
             "at_saved_address": False, "other_private_address_present": True},
            {"entry_id": "missing", "has_saved_identity": True, "identity_matched": False,
             "at_saved_address": False, "other_private_address_present": False},
            {"entry_id": "no-identity", "has_saved_identity": False, "identity_matched": False,
             "at_saved_address": False, "other_private_address_present": False},
        ])

    def test_roomba_discovery_bounds_responses_and_sanitizes_socket_errors(self):
        for error in (None, TimeoutError, OSError(PRIVATE)):
            with self.subTest(error=type(error).__name__):
                output = io.StringIO()
                with patch.object(MONITOR.Path, "open", return_value=io.StringIO('{"data":{"entries":[]}}')), \
                        patch.object(MONITOR.socket, "socket") as socket_factory, \
                        patch.object(sys, "argv", [str(SOURCE), "roomba-discovery"]), redirect_stdout(output):
                    probe = socket_factory.return_value.__enter__.return_value
                    probe.recvfrom.side_effect = error
                    probe.recvfrom.return_value = (b"{}", ("192.168.40.1", 5678))
                    self.assertEqual(MONITOR.main(), 2 if isinstance(error, OSError) else 0)
                report = json.loads(output.getvalue())
                self.assertNotIn(PRIVATE, output.getvalue())
                if isinstance(error, OSError):
                    self.assertEqual(report["status"], "unknown")
                    self.assertEqual(report["error_type"], "OSError")
                else:
                    self.assertEqual(report["datagrams_received"], 128 if error is None else 0)
                    self.assertEqual(report["response_limit_reached"], error is None)

    def deployment_check(self, before, after):
        """Run baseline and compare over a fake journal; each wait lets one report arrive."""
        journal, clock = [], [NOW]

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return clock[0]

        def add(checks):
            journal.append(json.dumps({"schema_version": 1, "observed_at": clock[0].isoformat(), "checks": {
                name: {"status": "unhealthy" if isinstance(value, list) else value,
                       **({"failures": value} if isinstance(value, list) else {})}
                for name, value in checks.items()}}))

        def invoke(*args):
            output = io.StringIO()
            with patch.object(sys, "argv", [str(SOURCE), *args]), redirect_stdout(output):
                code = MONITOR.main()
            return code, output.getvalue()

        pending = iter(after)

        def sleep(_seconds):
            clock[0] += timedelta(minutes=2)
            if (checks := next(pending, None)) is not None:
                add(checks)

        with patch.object(MONITOR, "datetime", Clock), \
                patch.object(MONITOR.time, "sleep", side_effect=sleep), \
                patch.object(MONITOR.time, "monotonic", side_effect=lambda: clock[0].timestamp()), \
                patch.object(MONITOR.subprocess, "run", side_effect=lambda argv, **_: subprocess.CompletedProcess(
                    argv, 0, stdout="Starting check\n" + "\n".join(journal))):
            if before is not None:
                add(before)
            clock[0] += timedelta(seconds=30)
            code, saved = invoke("baseline")
            self.assertEqual(code, 0)
            clock[0] += timedelta(seconds=30)
            code, result = invoke("compare", "--baseline", base64.b64encode(saved.encode()).decode())
        return code, json.loads(result)

    def test_deployment_check_fails_only_on_failures_absent_before_activation(self):
        def entry(name, state="setup_retry"):
            return {"domain": "roomba", "entry_id": name, "state": state}

        def script(name):
            return {"domain": "script", "item_id": name, "run_id": "differs"}

        offline = {"integrations": [entry("a")]}
        for name, before, after, new in (
            ("already failing", offline, [offline], None),
            ("mid-retry before", {"integrations": [entry("a", "setup_in_progress")]}, [offline], None),
            ("recovered", offline, [{"integrations": "healthy"}], None),
            ("settles after restart", offline, [{"integrations": [entry("a"), entry("b")]}, offline], None),
            # Unreachable devices warn rather than fail, even when new.
            ("device drops off mid-rollout", offline, [{"integrations": [entry("a"), entry("b")]}] * 9, None),
            ("new device mid-retry", {"integrations": "healthy"},
             [{"integrations": [entry("b", "setup_in_progress")]}] * 9, None),
            ("offline device now broken", offline, [{"integrations": [entry("a", "setup_error")]}] * 9,
             ["integrations:roomba/a:setup_error"]),
            ("another script", {"recent_traces": [script("old")]},
             [{"recent_traces": [script("old"), script("new")]}] * 9, ["recent_traces:script/new"]),
            ("check without a failure list", offline, [offline | {"version": "unhealthy"}] * 9, ["version:unhealthy"]),
            ("unreadable check", offline, [offline | {"repairs": "unknown"}] * 9, ["repairs:unknown"]),
            ("no baseline", None, [offline] * 9, None),
            ("no baseline, broken entry", None, [{"integrations": [entry("a", "setup_error")]}] * 9,
             ["integrations:roomba/a:setup_error"]),
            ("new critical entity", offline, [offline | {"critical_entities": [{"entity_id": "climate.x"}]}] * 9,
             ["critical_entities:climate.x"]),
            # The report from before activation must not count as evidence.
            ("no new report", offline, [], []),
        ):
            with self.subTest(name):
                code, result = self.deployment_check(before, after)
                self.assertEqual(code, 0 if new is None else 1, result)
                self.assertEqual(result["new_failures"], new or [])


if __name__ == "__main__":
    unittest.main()
