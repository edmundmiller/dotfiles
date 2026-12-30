"""Exercise the CLI over a local HA-protocol server, without physical devices."""

from contextlib import redirect_stdout
import io
import json
import os
import runpy
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from websockets.exceptions import WebSocketException
from websockets.sync.server import serve

CLI = (
    Path(sys.argv.pop(1))
    if len(sys.argv) > 1
    else Path(__file__).resolve().parents[1] / "hass-health.py"
)


class HassHealthTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(UTC)
        self.responses = {
            "get_config": {"version": "2026.9.2"},
            "get_states": [{"entity_id": "climate.test", "state": "heat"}],
            "config_entries/get": [
                {
                    "entry_id": "enabled",
                    "domain": "test",
                    "state": "loaded",
                    "disabled_by": None,
                    "title": "private integration title",
                    "data": {"password": "private credential"},
                },
                {
                    "entry_id": "disabled",
                    "domain": "backup",
                    "state": "not_loaded",
                    "disabled_by": "user",
                },
            ],
            "repairs/list_issues": {"issues": [{"ignored": True, "severity": "error"}]},
            "trace/list": [
                self.trace("new", 1),
                self.trace("old-error", 48, error="private payload"),
            ],
        }
        self.denied = None
        self.denied_domain = None
        self.trace_responses = None
        self.invalid_auth = False
        self.disconnect = False
        self.received = []
        self.server_errors = []
        self.discovery_events = []

        def handler(socket):
            try:
                socket.send(json.dumps({"type": "auth_required"}))
                auth = json.loads(socket.recv(timeout=3))
                self.assertEqual(
                    auth, {"type": "auth", "access_token": "fixture-token"}
                )
                socket.send(
                    json.dumps(
                        {"type": "auth_invalid" if self.invalid_auth else "auth_ok"}
                    )
                )
                if self.invalid_auth or self.disconnect:
                    return
                for raw in socket:
                    message = json.loads(raw)
                    self.received.append(message)
                    command = message["type"]
                    self.assertIn(command, self.responses)
                    denied = command == self.denied and (
                        self.denied_domain is None
                        or message.get("domain") == self.denied_domain
                    )
                    response = {
                        "id": message["id"],
                        "type": "result",
                        "success": not denied,
                    }
                    if denied:
                        response["error"] = {
                            "code": "unauthorized",
                            "message": "private-error-secret",
                        }
                    elif command == "trace/list" and self.trace_responses is not None:
                        response["result"] = self.trace_responses[message["domain"]]
                    else:
                        response["result"] = self.responses[command]
                    socket.send(json.dumps(response))
                    if command == "zeroconf/subscribe_discovery" and not denied:
                        for event in self.discovery_events:
                            socket.send(json.dumps({"id": message["id"], "type": "event", "event": event}))
            except (
                AssertionError,
                OSError,
                ValueError,
                KeyError,
                WebSocketException,
            ) as error:
                self.server_errors.append(error)

        self.server = serve(handler, "127.0.0.1", 0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.socket.getsockname()[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.thread.join(timeout=3)
        self.assertFalse(self.thread.is_alive())
        self.assertEqual(self.server_errors, [])

    def trace(self, run_id, hours, **extra):
        return {
            "domain": "script",
            "item_id": "test",
            "run_id": run_id,
            "state": "stopped",
            "script_execution": "finished",
            "last_step": "sequence/0",
            "timestamp": {
                "start": (self.now - timedelta(hours=hours)).isoformat(),
                "finish": self.now.isoformat(),
            },
            **extra,
        }

    def invoke(self, *args, env=None):
        environment = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith("HASS_")
        }
        environment.update({"HASS_TOKEN": "fixture-token"})
        environment.update(env or {})
        process = subprocess.run(
            [sys.executable, str(CLI), *args, "--url", self.url, "--json"],
            env=environment,
            text=True,
            capture_output=True,
            check=False,
            timeout=10,
        )
        self.assertEqual(process.stderr, "")
        self.assertNotIn("fixture-token", process.stdout)
        self.assertNotIn("private", process.stdout)
        return process.returncode, json.loads(process.stdout)

    def test_marketplace_inventory_filters_catalog_and_never_writes(self):
        self.responses["marketplace/repositories/list"] = [
            {"full_name": "author/installed", "category": "integration", "domain": "test",
             "installed": True, "installed_version": "2.3", "pending_upgrade": False,
             "description": "private catalog data", "local_path": "private directory"},
            {"full_name": "author/not-installed", "installed": False},
        ]
        self.responses["marketplace/critical/list"] = [
            {"repository": "author/removed", "reason": "malware", "acknowledged": False,
             "other": "private data"},
        ]
        code, result = self.invoke("marketplace-inventory")
        self.assertEqual(code, 0)
        self.assertEqual(result["result"]["installed"], [
            {"full_name": "author/installed", "category": "integration", "domain": "test",
             "installed_version": "2.3", "pending_upgrade": False},
        ])
        self.assertEqual(result["result"]["critical"], [
            {"repository": "author/removed", "reason": "malware", "acknowledged": False},
        ])
        self.assertEqual([request["type"] for request in self.received], [
            "marketplace/repositories/list", "marketplace/critical/list",
        ])
        self.denied = "marketplace/repositories/list"
        code, result = self.invoke("marketplace-inventory")
        self.assertEqual(code, 2)
        self.assertEqual(result["status"], "unknown")

    def test_network_discovery_reports_identity_and_address_changes_without_writes(self):
        self.responses["config_entries/get"] = [
            {"entry_id": "vacuum", "domain": "roomba", "state": "setup_retry"},
            {"entry_id": "printer", "domain": "brother", "state": "setup_retry"},
        ]
        self.responses["zeroconf/subscribe_discovery"] = None
        saved = {"data": {"entries": [
            {"entry_id": "vacuum", "domain": "roomba", "unique_id": "private-robot-id",
             "data": {"host": "192.168.40.3", "password": "private credential"}},
            {"entry_id": "printer", "domain": "brother", "unique_id": "private-serial",
             "data": {"host": "192.168.40.31"}},
        ]}}
        robot_name = "irobot-private-robot-id._amzn-alexa._tcp.local."
        self.discovery_events = [{"add": [
            {"name": robot_name, "type": "_amzn-alexa._tcp.local.", "ip_addresses": ["192.168.40.30"]},
            {"name": "roomba-private-robot-id._amzn-alexa._tcp.local.",
             "type": "_amzn-alexa._tcp.local.", "ip_addresses": ["192.168.40.32"]},
            # A prefix-only identity match must not count.
            {"name": "irobot-private-robot-id-other._amzn-alexa._tcp.local.",
             "type": "_amzn-alexa._tcp.local.", "ip_addresses": ["192.168.40.3"]},
            {"name": "Brother private printer._printer._tcp.local.", "type": "_printer._tcp.local.",
             "properties": {"serial": "PRIVATE-SERIAL", "private": "private credential"},
             "ip_addresses": ["192.168.40.31", "8.8.8.8", "fd00::31"]},
            {"name": "Brother other._printer._tcp.local.", "type": "_printer._tcp.local.",
             "properties": {"serial": "private-other"}, "ip_addresses": ["192.168.40.32"]},
        ]}, {"remove": [{"name": robot_name}]}]
        output = io.StringIO()
        original_open = Path.open

        def storage(path, *args, **kwargs):
            if str(path) == "/var/lib/hass/.storage/core.config_entries":
                self.assertEqual(args, ())  # Never open the saved entries for writing.
                self.assertEqual(kwargs, {})
                return io.StringIO(json.dumps(saved))
            return original_open(path, *args, **kwargs)

        # Exercise the public CLI and real WebSocket exchange, substituting only
        # the fixed private storage read. No test-only path option in production.
        with patch.object(Path, "open", autospec=True, side_effect=storage), \
                patch.dict(os.environ, {"HASS_TOKEN": "fixture-token"}), \
                patch.object(sys, "argv", [str(CLI), "network-discovery", "--url", self.url, "--json"]), \
                redirect_stdout(output), self.assertRaises(SystemExit) as exit_result:
            runpy.run_path(str(CLI), run_name="__main__")
        self.assertEqual(exit_result.exception.code, 0)
        exported = output.getvalue()
        for private in ("private", "fixture-token", "192.168.", "8.8.8.8", "fd00::"):
            self.assertNotIn(private, exported.replace("other_private_address_present", ""))
        report = json.loads(exported)
        self.assertEqual(report["entries"][0]["identity_matched_services"], [
            {"at_saved_address": False, "other_private_address_present": True},
        ])
        self.assertEqual(report["entries"][0]["candidate_services"], 2)
        self.assertEqual(report["entries"][1]["identity_matched_services"], [
            {"at_saved_address": True, "other_private_address_present": False},
        ])
        self.assertFalse(report["event_limit_reached"])
        self.assertEqual([request["type"] for request in self.received], [
            "config_entries/get", "zeroconf/subscribe_discovery",
        ])

    def test_homekit_identity_filters_other_devices_and_private_fields(self):
        self.responses["config_entries/get"][0].update(domain="homekit_controller", state="setup_retry")
        self.responses["config/device_registry/list"] = [
            {"config_entries": ["enabled"], "manufacturer": "Example", "model": "Outlet", "name": "private name", "identifiers": ["private identifier"]},
            {"config_entries": ["unrelated"], "manufacturer": "private", "model": "private"},
        ]
        self.responses["config/entity_registry/list"] = [
            {"config_entry_id": "enabled", "entity_id": "switch.outlet"},
            {"config_entry_id": "unrelated", "entity_id": "sensor.private"},
        ]
        self.responses["get_states"] = [{"entity_id": "switch.outlet", "state": "unavailable", "attributes": {"private": "private"}}]
        code, report = self.invoke("homekit-entry", "--entry-id", "enabled")
        self.assertEqual(code, 1)
        self.assertEqual(report["devices"], [{"manufacturer": "Example", "model": "Outlet"}])
        self.assertEqual(report["entities"], [{"entity_id": "switch.outlet", "state": "unavailable"}])
        self.assertFalse(report["reload_requested"])
        self.assertEqual(report["state_after"], "setup_retry")
        for domain, state, disabled in (("matter", "setup_retry", None), ("homekit_controller", "loaded", None), ("homekit_controller", "setup_retry", "user")):
            with self.subTest(domain=domain, state=state, disabled=disabled):
                self.responses["config_entries/get"][0].update(domain=domain, state=state, disabled_by=disabled)
                code, report = self.invoke("homekit-entry", "--entry-id", "enabled", "--reload")
                self.assertEqual(code, 2)
                self.assertEqual(report["status"], "unknown")

    def health(self, *extra):
        return self.invoke(
            "health",
            "--expected-version",
            "2026.9.2",
            "--entity",
            "climate.test",
            *extra,
        )

    def test_diagnostic_request_is_private_and_does_not_change_health_semantics(self):
        with tempfile.TemporaryDirectory() as directory:
            request_path = Path(directory) / "capture.json"
            self.responses["get_states"].append({
                "entity_id": "climate.master_suite", "state": "unavailable",
                "attributes": {"secret": "private"},
            })
            for state, code, queued in [("unavailable", 1, "unavailable"),
                                        ("unknown", 1, "unknown"), ("heat", 0, "available")]:
                self.responses["get_states"][-1]["state"] = state
                result_code, report = self.health(
                    "--entity", "climate.master_suite", "--climate-capture-request", str(request_path),
                )
                self.assertEqual(result_code, code)
                sample = json.loads(request_path.read_text())
                self.assertEqual(set(sample), {"observed_at", "state"})
                self.assertEqual(sample["state"], queued)
                self.assertEqual(sample["observed_at"], report["observed_at"])
                self.assertEqual(request_path.stat().st_mode & 0o777, 0o644)
                self.assertNotIn("private", request_path.read_text())

    def test_pura_area_diagnosis_distinguishes_overrides_hidden_categories_and_missing_serial(self):
        self.responses["trace/get"] = self.trace("new", 1, config={"sequence": [{
            "action": "pura.start_timer", "data": {"area_id": ["living_room"], "private": "private"},
        }]})
        self.responses["config_entries/get"].append({
            "entry_id": "pura", "domain": "pura", "state": "loaded", "disabled_by": None,
        })
        self.responses["config/device_registry/list"] = [
            {"id": "diffuser", "area_id": "living_room", "serial_number": "private serial"},
        ]
        self.responses["config/entity_registry/list"] = [
            {"entity_id": "sensor.diffuser", "config_entry_id": "pura", "device_id": "diffuser", "area_id": "entrance"},
            {"entity_id": "switch.disabled", "config_entry_id": "pura", "device_id": "diffuser", "disabled_by": "user", "entity_category": "config"},
            {"entity_id": "switch.hidden", "config_entry_id": "pura", "device_id": "diffuser", "hidden_by": "user"},
            {"entity_id": "sensor.unrelated", "config_entry_id": "enabled", "device_id": "diffuser"},
        ]
        code, report = self.health("--pura-area", "living_room")
        self.assertEqual(code, 1)
        targets = report["checks"]["pura_targets"]
        self.assertEqual(targets["status"], "unhealthy")
        self.assertEqual([target["entity_id"] for target in targets["entities"]], ["sensor.diffuser", "switch.disabled", "switch.hidden"])
        self.assertTrue(targets["latest_trace_area_matches"])
        self.assertFalse(any(target["area_candidate"] for target in targets["entities"]))
        self.assertFalse(targets["entities"][0]["in_requested_area"])
        self.responses["trace/get"]["config"]["sequence"][0]["target"] = {"area_id": "kitchen"}
        code, report = self.health("--pura-area", "living_room")
        self.assertEqual((code, report["checks"]["pura_targets"]["status"]), (2, "unknown"))
        self.responses["trace/get"]["config"]["sequence"][0].pop("target")
        self.responses["config/entity_registry/list"][0]["area_id"] = None
        code, report = self.health("--pura-area", "living_room")
        self.assertEqual((code, report["checks"]["pura_targets"]["status"]), (0, "healthy"))
        self.responses["config/device_registry/list"][0]["serial_number"] = None
        code, report = self.health("--pura-area", "living_room")
        self.assertEqual(code, 1)
        self.assertFalse(report["checks"]["pura_targets"]["entities"][0]["has_serial_number"])
        self.denied = "config/device_registry/list"
        code, report = self.health("--pura-area", "living_room")
        self.assertEqual((code, report["checks"]["pura_targets"]["status"]), (2, "unknown"))

    def test_failed_trace_details_are_bounded_private_and_preserve_failure(self):
        self.trace_responses = {
            "automation": [],
            "script": [self.trace(str(index), 1, error="private error") for index in range(12)],
        }
        self.responses["trace/get"] = self.trace(
            "detail", 1, error="extra keys not allowed @ data['private payload']",
            config={"password": "private"}, variables={"secret": "private"},
            trace={"sequence/0": [{"error": "private", "timestamp": self.now.isoformat()}]},
        )
        code, report = self.health("--failure-details")
        self.assertEqual((code, report["status"]), (1, "unhealthy"))
        traces = report["checks"]["recent_traces"]
        self.assertEqual(len(traces["failure_details"]), 10)
        self.assertEqual(traces["failure_details_omitted"], 2)
        self.assertEqual(traces["failure_details"][0]["error_codes"], ["invalid_service_data"])
        self.assertEqual(traces["failure_details"][0]["steps"][0]["path"], "sequence/0")
        self.assertTrue(traces["failure_details"][0]["steps"][0]["has_error"])
        for error, expected in (
            ("Unable to start timer(s) - no valid Pura devices were targeted", ["no_devices_targeted"]),
            ("Away mode is currently active. private", ["away_mode_active"]),
            ("private unrecognized error", []),
        ):
            self.responses["trace/get"]["error"] = error
            code, report = self.health("--failure-details")
            self.assertEqual(code, 1)
            self.assertEqual(report["checks"]["recent_traces"]["failure_details"][0]["error_codes"], expected)
        self.denied = "trace/get"
        code, report = self.health("--failure-details")
        self.assertEqual((code, report["status"]), (1, "unhealthy"))
        self.assertEqual(report["checks"]["recent_traces"]["failure_details"][0]["status"], "unknown")

    def test_healthy_ignores_disabled_integrations_dismissed_repairs_and_old_errors(
        self,
    ):
        code, report = self.health()
        self.assertEqual(code, 0)
        self.assertEqual(report["status"], "healthy")
        self.assertEqual(report["checks"]["recent_traces"]["failures"], [])
        self.assertEqual(
            report["not_checked"],
            ["restic_backup_freshness", "physical_device_outcomes"],
        )

    def test_expected_warning_is_retained_but_new_or_escalated_repairs_fail(self):
        warning = {
            "domain": "backup",
            "issue_id": "automatic_backup_failed",
            "created": "2026-04-17T04:28:36.370422+00:00",
            "severity": "warning",
        }
        self.responses["repairs/list_issues"] = {"issues": [warning]}
        code, _ = self.health()
        self.assertEqual(code, 1, "Diagnostics must stay strict by default")
        expected = (
            "--expected-warning",
            "backup/automatic_backup_failed@2026-04-17T04:28:36.370422+00:00",
        )
        code, report = self.health(*expected)
        self.assertEqual(code, 0)
        self.assertEqual(report["checks"]["repairs"]["issues"], [warning])
        self.assertEqual(report["checks"]["repairs"]["failures"], [])

        for change in (
            {"created": "2026-11-09T04:28:36.370422+00:00"},
            {"severity": "error"},
            {"domain": "other"},
            {"issue_id": "other_failure"},
        ):
            with self.subTest(change=change):
                unexpected = warning | change
                self.responses["repairs/list_issues"] = {
                    "issues": [warning, unexpected]
                }
                code, report = self.health(*expected)
                self.assertEqual(code, 1)
                self.assertEqual(
                    report["checks"]["repairs"]["failures"], [unexpected]
                )

        self.responses["repairs/list_issues"] = {"issues": [warning]}
        self.responses["config_entries/get"][0]["state"] = "setup_retry"
        code, report = self.health(*expected)
        self.assertEqual(code, 1)
        self.assertEqual(report["checks"]["integrations"]["status"], "unhealthy")
        self.denied = "repairs/list_issues"
        self.responses["config_entries/get"][0]["state"] = "loaded"
        code, report = self.health(*expected)
        self.assertEqual(code, 2)
        self.assertEqual(report["checks"]["repairs"]["status"], "unknown")

    def test_expected_offline_covers_only_unreachable_entries_of_that_domain(self):
        entry = self.responses["config_entries/get"][0]
        for state, domain, expected in (
            ("setup_retry", "test", 0),
            ("setup_in_progress", "test", 0),
            ("setup_error", "test", 1),
            ("migration_error", "test", 1),
            ("not_loaded", "test", 1),
            ("setup_retry", "other", 1),
        ):
            with self.subTest(state=state, domain=domain):
                entry.update(state=state, domain=domain)
                code, report = self.health("--expected-offline", "test")
                self.assertEqual(code, expected)
                self.assertEqual(report["checks"]["integrations"]["entries"][0]["state"], state)
        entry.update(state="setup_retry", domain="test")
        self.assertEqual(self.health()[0], 1, "Diagnostics must stay strict by default")

    def test_expected_offline_entry_keeps_siblings_and_setup_errors_visible(self):
        entries = self.responses["config_entries/get"]
        entries[0].update(domain="roomba", state="setup_retry")
        expected = ("--expected-offline", "brother", "--expected-offline", "roomba/enabled")
        self.assertEqual(self.health(*expected)[0], 0)
        entries.append({"domain": "roomba", "entry_id": "other", "state": "setup_retry"})
        code, report = self.health(*expected)
        self.assertEqual(code, 1)
        self.assertEqual([e["entry_id"] for e in report["checks"]["integrations"]["failures"]], ["other"])
        entries[-1].update(state="loaded")
        entries[0].update(state="setup_error")
        self.assertEqual(self.health(*expected)[0], 1)

    def test_ignored_integrations_are_excluded_but_enabled_unloaded_entries_fail(self):
        self.responses["config_entries/get"].append(
            {
                "entry_id": "ignored",
                "domain": "ecobee",
                "source": "ignore",
                "state": "not_loaded",
                "disabled_by": None,
            }
        )
        code, report = self.health()
        self.assertEqual(code, 0)
        self.assertEqual(report["checks"]["integrations"]["failures"], [])
        self.assertEqual(
            report["checks"]["integrations"]["entries"],
            [{"entry_id": "enabled", "domain": "test", "state": "loaded"}],
        )

        self.responses["config_entries/get"][0]["state"] = "not_loaded"
        code, report = self.health()
        self.assertEqual(code, 1)
        self.assertEqual(
            report["checks"]["integrations"]["failures"],
            [{"entry_id": "enabled", "domain": "test", "state": "not_loaded"}],
        )

    def test_integration_failure_reason_codes_omit_private_parameters(self):
        self.responses["config_entries/get"][0].update(
            domain="matter", state="setup_retry",
            reason="Cannot connect to host private.example:5580: Connect call failed private password",
        )
        code, report = self.health()
        self.assertEqual(code, 1)
        failure = report["checks"]["integrations"]["failures"][0]
        self.assertEqual(failure["domain"], "matter")
        self.assertEqual(failure["failure_reason_codes"], ["connection_failed"])

    def test_bluetooth_retry_signatures_do_not_expose_error_parameters(self):
        for reason, expected in (
            (
                "Bluetooth adapter None with address AA:BB:CC:DD:EE:FF not found",
                ["adapter_not_found"],
            ),
            (
                "private adapter: Failed to start Bluetooth: "
                "[org.bluez.Error.NotReady] private exception parameter",
                ["bluez_not_ready"],
            ),
            ("private unrecognized error", []),
            (None, []),
        ):
            with self.subTest(reason=reason):
                self.responses["config_entries/get"][0].update(
                    domain="bluetooth", state="setup_retry", reason=reason
                )
                code, report = self.health()
                self.assertEqual(code, 1)
                self.assertEqual(
                    report["checks"]["integrations"]["failures"],
                    [
                        {
                            "entry_id": "enabled",
                            "domain": "bluetooth",
                            "state": "setup_retry",
                            "retry_reason_codes": expected,
                        }
                    ],
                )
                self.assertNotIn("AA:BB:CC:DD:EE:FF", json.dumps(report))

    def test_empty_trace_error_is_a_failure_in_health_and_trace_list(self):
        self.trace_responses = {
            "automation": [],
            "script": [self.trace("timeout", 0, error=""), self.trace("success", 1)],
        }
        code, report = self.health()
        self.assertEqual(code, 1)
        self.assertEqual(report["status"], "unhealthy")
        failures = report["checks"]["recent_traces"]["failures"]
        self.assertEqual([trace["run_id"] for trace in failures], ["timeout"])
        self.assertTrue(failures[0]["has_error"])

        code, report = self.invoke("traces", "list", "--domain", "script")
        self.assertEqual(code, 0)
        self.assertEqual(
            [(trace["run_id"], trace["has_error"]) for trace in report["result"]["traces"]],
            [("timeout", True), ("success", False)],
        )

    def test_partial_trace_reads_preserve_failures_and_report_incomplete_domains(self):
        self.denied = "trace/list"
        for denied_domain, readable_domain in (
            ("automation", "script"),
            ("script", "automation"),
        ):
            for failed in (True, False):
                with self.subTest(denied_domain=denied_domain, failed=failed):
                    self.denied_domain = denied_domain
                    self.trace_responses = {
                        readable_domain: [
                            self.trace(
                                "readable", 0, domain=readable_domain,
                                **({"error": "private failure"} if failed else {}),
                            )
                        ]
                    }
                    code, report = self.health()
                    self.assertEqual(code, 1 if failed else 2)
                    expected_status = "unhealthy" if failed else "unknown"
                    self.assertEqual(report["status"], expected_status)
                    traces = report["checks"]["recent_traces"]
                    self.assertEqual(traces["status"], expected_status)
                    self.assertEqual(traces["incomplete_domains"], [denied_domain])
                    self.assertEqual(traces["retained_runs"], 1)
                    self.assertEqual(
                        [(trace["domain"], trace["run_id"]) for trace in traces["failures"]],
                        [(readable_domain, "readable")] if failed else [],
                    )

    def test_failures_and_unknown_checks_are_distinct(self):
        self.responses["config_entries/get"][0]["state"] = "setup_retry"
        self.responses["get_states"] = []
        self.responses["trace/list"] = [
            self.trace("failed", 0, error="private exception")
        ]
        self.denied = "repairs/list_issues"
        code, report = self.health("--expected-version", "2026.10.1")
        self.assertEqual(code, 1)
        self.assertEqual(report["status"], "unhealthy")
        checks = report["checks"]
        self.assertEqual(checks["repairs"]["status"], "unknown")
        self.assertEqual(checks["version"]["status"], "unhealthy")
        self.assertEqual(
            checks["critical_entities"]["failures"],
            [{"entity_id": "climate.test", "state": "missing"}],
        )
        self.assertEqual(
            checks["integrations"]["failures"],
            [{"entry_id": "enabled", "domain": "test", "state": "setup_retry"}],
        )
        self.assertTrue(checks["recent_traces"]["failures"][0]["has_error"])

    def test_incomplete_evidence_never_reports_healthy(self):
        for case in ("no_traces", "denied", "no_expectations", "not_triggered"):
            with self.subTest(case=case):
                self.responses["trace/list"] = (
                    [] if case == "no_traces" else [self.trace("new", 0)]
                )
                if case == "not_triggered":
                    self.responses["trace/list"] = [
                        self.trace("skipped", 0, not_triggered=True)
                    ]
                self.denied = "trace/list" if case == "denied" else None
                code, report = (
                    self.invoke("health")
                    if case == "no_expectations"
                    else self.health()
                )
                self.assertEqual(code, 2)
                self.assertEqual(report["status"], "unknown")

    def test_unavailable_entities_and_active_repairs_fail(self):
        for state in ("unknown", "unavailable"):
            with self.subTest(state=state):
                self.responses["get_states"][0]["state"] = state
                self.responses["repairs/list_issues"] = {
                    "issues": [
                        {
                            "domain": "test",
                            "issue_id": "reauth",
                            "severity": "error",
                            "ignored": False,
                        }
                    ]
                }
                code, report = self.health()
                self.assertEqual(code, 1)
                self.assertEqual(
                    report["checks"]["critical_entities"]["failures"][0]["state"], state
                )
                self.assertEqual(
                    report["checks"]["repairs"]["issues"][0]["issue_id"], "reauth"
                )

    def test_trace_list_sorts_limits_and_filters_output(self):
        self.responses["trace/list"] = [
            self.trace("old", 3),
            self.trace("new", 0, error="private service data"),
        ]
        code, report = self.invoke(
            "traces", "list", "--domain", "script", "--item-id", "test", "--limit", "1"
        )
        self.assertEqual(code, 0)
        self.assertEqual(report["result"]["total"], 2)
        self.assertEqual(
            [trace["run_id"] for trace in report["result"]["traces"]], ["new"]
        )
        self.assertEqual(self.received[0]["item_id"], "test")

    def test_trace_get_exposes_paths_conditions_and_context_but_no_payloads(self):
        self.responses["trace/get"] = self.trace(
            "failed",
            0,
            error="private top-level error",
            config={"private": "secret"},
            context={"id": "child", "parent_id": "parent", "user_id": "private-user"},
            trace={
                "sequence/0": [
                    {
                        "timestamp": self.now.isoformat(),
                        "error": "private error",
                        "changed_variables": {"private": "secret"},
                        "result": {"result": False, "params": "private"},
                    }
                ]
            },
        )
        code, report = self.invoke(
            "traces",
            "get",
            "--domain",
            "script",
            "--item-id",
            "test",
            "--run-id",
            "failed",
        )
        self.assertEqual(code, 0)
        self.assertEqual(report["status"], "ok")
        detail = report["result"]
        self.assertEqual(detail["context"], {"id": "child", "parent_id": "parent"})
        self.assertEqual(detail["steps"][0]["path"], "sequence/0")
        self.assertTrue(detail["steps"][0]["has_error"])
        self.assertIs(detail["steps"][0]["condition_result"], False)

        self.responses["trace/get"]["error"] = ""
        self.responses["trace/get"]["trace"]["sequence/0"][0]["error"] = ""
        self.responses["trace/get"]["trace"]["sequence/1"] = [{}]
        code, report = self.invoke(
            "traces", "get", "--domain", "script", "--item-id", "test",
            "--run-id", "failed",
        )
        self.assertEqual(code, 0)
        self.assertEqual(report["status"], "ok")
        self.assertTrue(report["result"]["has_error"])
        self.assertEqual(
            {step["path"]: step["has_error"] for step in report["result"]["steps"]},
            {"sequence/0": True, "sequence/1": False},
        )

    def test_authentication_failure_and_missing_token_are_json_errors(self):
        self.invalid_auth = True
        code, report = self.health()
        self.assertEqual(code, 2)
        self.assertIn("rejected the token", report["error"])
        code, report = self.invoke("health", env={"HASS_TOKEN": ""})
        self.assertEqual(code, 2)
        self.assertIn("Set HASS_TOKEN", report["error"])
        self.assertEqual(self.received, [])

    def test_disconnection_is_unknown_not_an_empty_healthy_report(self):
        self.disconnect = True
        code, report = self.health()
        self.assertEqual(code, 2)
        self.assertEqual(report["status"], "unknown")
        self.assertTrue(
            all(value["status"] == "unknown" for value in report["checks"].values())
        )
        self.assertEqual(len(report["checks"]), 5)


if __name__ == "__main__":
    unittest.main()
