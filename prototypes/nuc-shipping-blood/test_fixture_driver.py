"""Side-by-side checks. Neither the legacy oracle nor Blood can contact GitHub."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fixture_driver import (
    FIXTURE_BINARY, RecordedTransport, blood_fixture_turn, run_repair_release_fixture,
    run_shipping_fixture, sync_fixture_receipt,
)

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts import nuc_repair, nuc_service_repair, nuc_shipping  # noqa: E402

SHA = "a" * 40
MOVED = "b" * 40
CLOCK = "2026-01-01T00:00:00Z"
REQUEST = {"sha": SHA, "owner": "thread", "authority": "explicit fixture approval"}
RECEIPT = {"schemaVersion": 2, "status": "active", "authority": {"mode": "full"}, "extension": {"keep": 17}}
OBSERVED = {"actor": "shipper", "main": SHA, "clock": CLOCK, "pages": []}
RUN = {"id": 7, "head_sha": MOVED, "display_title": f"Deploy NUC {SHA}", "actor": {"login": "shipper"},
       "event": "workflow_dispatch", "created_at": CLOCK, "html_url": "https://fixture.invalid/run/7"}


def legacy_shipping(root, command, request, evidence):
    """Execute only the Python decision logic, with a closed local transport."""
    path = root / "receipt.json"
    receipt = json.loads(path.read_text())
    options = request.get("options", {})
    args = SimpleNamespace(command=command, sha=request.get("sha"), thread=request.get("owner"),
                           deployment_authority=request.get("authority", ""), no_deploy=request.get("no_deploy", False),
                           orb_pilot=options.get("orb", False), recover_orb_pilot=options.get("recover", False),
                           ha_monitor=options.get("monitor", False), ha_reload=options.get("reload", False),
                           preserve_ha=options.get("preserve", False))
    transport = RecordedTransport(root, evidence)

    def api(endpoint, payload=None, paginate=False):
        response = transport.call("GET" if payload is None else "POST", endpoint, payload)
        if endpoint == "user":
            return {"login": response}
        if endpoint.endswith("/git/ref/heads/main"):
            return {"object": {"sha": response}}
        if "/runs?" in endpoint:
            assert paginate
        return response

    with patch.object(nuc_shipping, "github_api", api), patch.object(nuc_shipping, "datetime") as clock:
        clock.now.return_value = datetime.fromisoformat(CLOCK)
        try:
            nuc_shipping.shipping_command(args, receipt, path)
            nuc_shipping.save_shipping_receipt(path, receipt)
            return 0, receipt["nucShipping"], ""
        except (ValueError, KeyError) as error:
            return 1, None, f"NUC shipping stopped: {error}"


class ShippingFixtureTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=FIXTURE_BINARY.parent)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.reference = self.root / "reference"
        self.reference.mkdir()
        for root in [self.root, self.reference]:
            sync_fixture_receipt(root / "receipt.json", RECEIPT)

    def candidate(self, command="request", request=REQUEST, evidence=OBSERVED):
        return run_shipping_fixture(self.root, command, request, RecordedTransport(self.root, evidence))

    def trace(self, root):
        path = root / "transport.jsonl"
        return [json.loads(row) for row in path.read_text().splitlines()] if path.exists() else []

    def compare(self, command="request", request=REQUEST, evidence=OBSERVED):
        result = self.candidate(command, request, evidence)
        self.assertEqual(result, legacy_shipping(self.reference, command, request, evidence))
        self.assertEqual(self.trace(self.root), self.trace(self.reference))
        self.assertEqual(json.loads((self.root / "receipt.json").read_text()),
                         json.loads((self.reference / "receipt.json").read_text()))
        return result

    def test_exact_guards_and_opt_in_payload(self):
        for invalid in [REQUEST | {"sha": "A" * 40}, REQUEST | {"authority": " "},
                        REQUEST | {"options": {"reload": True}}, REQUEST | {"options": {"recover": True}}]:
            self.assertEqual(self.compare(request=invalid)[0], 1)
        self.assertEqual(self.trace(self.root), [])
        request = REQUEST | {"options": {"orb": True, "recover": True, "monitor": True, "preserve": True}}
        self.assertIn("main moved", self.compare(request=request, evidence=OBSERVED | {"main": MOVED})[2])
        self.assertEqual(self.compare(request=request)[0], 0)
        posts = [item for item in self.trace(self.root) if item["method"] == "POST"]
        self.assertEqual([item["payload"] for item in posts], [{"ref": "main", "inputs": {
            "expected_sha": SHA, "orb_pilot": "true", "recover_orb_pilot": "true", "ha_monitor": "true", "preserve_ha": "true"}}])
        self.assertIn("different HA continuity", self.compare(request=request | {"options": request["options"] | {"preserve": False}})[2])

    def test_explicit_skip_is_offline_and_never_rearmed(self):
        self.assertEqual(self.compare(request=REQUEST | {"no_deploy": True}, evidence={})[1]["state"], "skipped")
        self.assertIn("explicitly skipped", self.compare(evidence={})[2])
        self.assertEqual(self.trace(self.root), [])

    def test_unknown_never_resends_even_across_multiple_pages(self):
        self.assertIn("outcome unknown", self.compare(evidence=OBSERVED | {"dispatch": "lost"})[2])
        self.assertEqual(json.loads((self.root / "receipt.json").read_text())["nucShipping"]["state"], "dispatch_unknown")
        pages = [{"workflow_runs": [RUN]}, {"workflow_runs": [RUN | {"id": 8}]}]
        self.assertIn("not uniquely visible", self.compare(evidence=OBSERVED | {"pages": pages})[1]["nextAction"])
        unrelated = [RUN | {"event": "push"}, RUN | {"actor": {"login": "other"}},
                     RUN | {"created_at": "2025-12-31T23:59:59Z"}, RUN | {"display_title": f"Deploy NUC {MOVED}"}]
        self.assertEqual(self.compare("reconcile", {}, {"pages": [{"workflow_runs": unrelated}, pages[0]]})[1]["deploymentRunId"], 7)
        self.assertEqual(self.compare("reconcile", {}, {})[1]["deploymentRunUrl"], RUN["html_url"])
        self.assertEqual([item["method"] for item in self.trace(self.root)].count("POST"), 1)

    def test_shipping_timeout_distinguishes_retryable_preflight_from_ambiguous_post(self):
        self.assertIn("actor read timed out", self.compare(evidence=OBSERVED | {"latency": {"actor": 30}})[2])
        self.assertEqual(json.loads((self.root / "receipt.json").read_text())["nucShipping"]["state"], "request_pending")
        delayed = OBSERVED | {"latency": {"main": 3, "dispatch": 30}}
        self.assertIn("Dispatch outcome unknown", self.compare(evidence=delayed)[2])
        self.assertEqual(json.loads((self.root / "receipt.json").read_text())["nucShipping"]["state"], "dispatch_unknown")
        found = OBSERVED | {"pages": [{"workflow_runs": [RUN]}]}
        self.assertEqual(self.compare(evidence=found)[1]["deploymentRunId"], 7)
        self.assertEqual([row["at"] for row in self.trace(self.root) if row["method"] == "POST"], [3])

    def test_concurrent_initial_deliveries_post_once(self):
        found = OBSERVED | {"pages": [{"workflow_runs": [RUN]}]}
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.candidate(evidence=found), range(2)))
        self.assertEqual([result[1]["deploymentRunId"] for result in results], [7, 7])
        self.assertEqual([item["method"] for item in self.trace(self.root)], ["GET", "GET", "POST", "GET"])

    def test_crash_after_send_and_concurrent_replays_never_dispatch_again(self):
        code = """
import json, sys
from pathlib import Path
from fixture_driver import RecordedTransport, run_shipping_fixture
root = Path(sys.argv[1])
request, evidence = json.load(sys.stdin)
run_shipping_fixture(root, 'request', request, RecordedTransport(root, evidence))
"""
        result = subprocess.run([sys.executable, "-c", code, str(self.root)], cwd=FIXTURE_BINARY.parent.parent,
                                input=json.dumps([REQUEST, OBSERVED | {"dispatch": "exit-after-send"}]),
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 72, result.stderr)
        receipt = json.loads((self.root / "receipt.json").read_text())
        self.assertEqual(receipt["nucShipping"]["state"], "dispatch_unknown")
        self.assertEqual(receipt["extension"], {"keep": 17})
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.candidate(evidence={"pages": [{"workflow_runs": [RUN]}]}), range(2)))
        self.assertEqual([result[1]["deploymentRunId"] for result in results], [7, 7])
        self.assertEqual([item["method"] for item in self.trace(self.root)].count("POST"), 1)

    def test_directory_sync_failure_cannot_send(self):
        fsync = os.fsync
        def fail_claim_directory_sync(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                persisted = json.loads((self.root / "receipt.json").read_text())
                if persisted["nucShipping"]["state"] == "dispatch_unknown":
                    raise OSError("fixture directory sync lost")
            return fsync(fd)

        with patch("fixture_driver.os.fsync", side_effect=fail_claim_directory_sync):
            self.assertIn("fixture directory sync lost", self.candidate()[2])
        self.assertNotIn("POST", [item["method"] for item in self.trace(self.root)])
        self.assertEqual(json.loads((self.root / "receipt.json").read_text())["nucShipping"]["state"], "dispatch_unknown")
        self.assertEqual(self.candidate(evidence={"pages": []})[0], 0)
        self.assertNotIn("POST", [item["method"] for item in self.trace(self.root)])


REPAIR_RUN = {"id": 42, "run_attempt": 2, "head_repository": {"full_name": "edmundmiller/dotfiles"},
              "head_branch": "main", "head_sha": SHA, "path": ".github/workflows/deploy-nuc.yml",
              "event": "workflow_dispatch", "display_title": f"Deploy NUC {SHA}", "status": "completed", "conclusion": "failure"}


class RepairFixtureTests(unittest.TestCase):
    def test_probe_candidate_matches_reference_admission_and_diagnostics(self):
        source = "before\n" + nuc_repair.BAD + "after\n"
        proposal = {"fix": "zsh-probe-rc", "run": 42, "attempt": 2, "base": SHA}
        case = {"command": "admit-probe", "main": SHA, "run": REPAIR_RUN, "failed": [nuc_repair.HEALTH],
                "source": source, "proposal": proposal}
        for overrides in [{}, {"failed": [nuc_repair.HEALTH, "other"]}, {"main": MOVED},
                          {"source": source * 2}, {"proposal": proposal | {"patch": "ignored?"}},
                          {"proposal": proposal | {"attempt": 1}}]:
            variant = case | overrides
            result = blood_fixture_turn("repair-fixture", variant)
            try:
                expected = nuc_repair.candidate(variant["proposal"], enabled="probe-only", run=variant["run"],
                                                failed_steps=variant["failed"], main=variant["main"], source=variant["source"])
            except ValueError as error:
                self.assertEqual((result["action"], result["diagnostic"]), ("refuse", str(error)))
            else:
                self.assertEqual((result["action"], result["source"]), ("admit", expected))
                restore = {"command": "restore-probe", "main": MOVED, "repair": MOVED, "source": source, "current": expected}
                self.assertEqual(blood_fixture_turn("repair-fixture", restore)["source"], source)
                self.assertEqual(blood_fixture_turn("repair-fixture", restore | {"current": expected + "# drift"})["action"], "refuse")

    def test_host_followup_uses_readback_identity_and_each_started_jobs_rollback(self):
        activation = {"name": "Fetch, build, activate and verify on the NUC", "conclusion": "failure"}
        job = {"name": "deploy", "conclusion": "failure", "steps": [activation]}
        check = {"command": "host-followup", "operation": "repair-service", "failed_attempt": 2,
                 "latest_attempt": 2, "source": "fixture fixed", "current": "fixture fixed", "main": SHA,
                 "dispatch": {"workflow_run_id": 42, "expected_sha": SHA},
                 "run": REPAIR_RUN | {"display_title": f"Check NUC probe {SHA}"}}

        def report(jobs, **overrides):
            return blood_fixture_turn("repair-fixture", check | {"jobs": {"total_count": len(jobs), "jobs": jobs}} | overrides)

        recovered = job | {"log": "2026-01-01T00:00:00Z repair_rollback=verified_previous_closure\n"}
        self.assertEqual(report([recovered])["action"], "restore-eligible")
        self.assertEqual(report([job, recovered])["action"], "hold")
        self.assertEqual(report([recovered], run=REPAIR_RUN | {"id": 43})["action"], "hold")
        self.assertEqual(report([recovered], current="newer source")["action"], "hold")
        self.assertEqual(report([recovered], latest_attempt=3)["action"], "hold")
        down = recovered | {"log": recovered["log"] + "2026-01-01T00:01:00Z repair_rollback=ha_down\n"}
        self.assertEqual(report([down])["signature"], "HA down after rollback")
        self.assertEqual(report([down])["action"], "hold")
        success = job | {"conclusion": "success", "steps": [activation | {"conclusion": "success"}]}
        succeeded = check["run"] | {"conclusion": "success"}
        self.assertEqual(report([success], run=succeeded)["action"], "remember-eligible")
        self.assertEqual(report([job], run=succeeded)["action"], "hold")


TIMEOUT_PATH = "modules/services/example/default.nix"
TIMEOUT_ORIGINAL = '''{ ... }: {
  systemd.services.example = {
    wantedBy = [ "multi-user.target" ];
    serviceConfig = {
      ExecStart = "fixture-command";
      TimeoutStartSec = 45;
    };
  };
}'''
TIMEOUT_FIXED = TIMEOUT_ORIGINAL.replace("= 45;", "= 90;")


def timeout_fixture():
    return {"command": "admit-service", "main": SHA, "run": REPAIR_RUN,
            "files": [{"path": TIMEOUT_PATH, "status": "modified", "source": TIMEOUT_ORIGINAL}],
            "jobs": {"total_count": 1, "jobs": [{"name": "deploy", "conclusion": "failure",
                                                 "log": "example.service: start operation timed out"}]},
            "proposal": {"fix": "sandbox", "run": 42, "attempt": 2, "base": SHA,
                         "candidate": {"path": TIMEOUT_PATH, "source": TIMEOUT_FIXED, "observation": "service-start-timeout"}}}


class RepairReleaseFixtureTests(unittest.TestCase):
    def test_service_excerpt_and_candidate_match_owner_generated_bytes(self):
        fixture = timeout_fixture()
        scope = nuc_service_repair.scope(TIMEOUT_PATH, TIMEOUT_ORIGINAL, "service-start-timeout")
        expected, name = nuc_service_repair.admit(TIMEOUT_ORIGINAL, scope, fixture["proposal"]["candidate"])
        proposed = blood_fixture_turn("repair-fixture", fixture)
        self.assertEqual((proposed["action"], proposed["source"], proposed["name"]), ("admit", expected, name))
        for candidate in [fixture["proposal"]["candidate"] | {"source": TIMEOUT_FIXED.replace("fixture-command", "foreign")},
                          fixture["proposal"]["candidate"] | {"unexpected": "extra"}]:
            denied = blood_fixture_turn("repair-fixture", fixture | {"proposal": fixture["proposal"] | {"candidate": candidate}})
            self.assertEqual(denied["action"], "refuse")

    def test_parser_equivalence_accepts_only_the_owner_generated_edit(self):
        fixture = timeout_fixture()
        original = '''{ ... }: {
  appleHealthSync = {
    enable = true;
  };
}'''
        fixture["known_source"] = original
        fixture["jobs"]["jobs"][0]["log"] = "protected unit gatus.service would change; refusing activation"
        scope = nuc_service_repair.scope(nuc_service_repair.HOST, original, "protected-gatus-change")
        equivalent = scope["source"].replace("    enable = true;", "    registry = { gatus = null; }; # fixture\n    enable = true;")
        for source in [equivalent,
                       equivalent.replace("gatus = null", "gatus = false"),
                       equivalent.replace("enable = true", "enable = false"),
                       equivalent.replace("gatus = null;", "gatus = ;"),
                       equivalent + "\n{ unexpected = true; }"]:
            with self.subTest(source=source):
                proposal = scope | {"source": source}
                fixture["proposal"]["candidate"] = proposal
                result = blood_fixture_turn("repair-fixture", fixture)
                try:
                    fixed, name = nuc_service_repair.admit(original, scope, proposal)
                except ValueError as error:
                    self.assertEqual((result["action"], result["diagnostic"]), ("refuse", str(error)))
                else:
                    self.assertEqual((result["action"], result["source"], result["name"]), ("admit", fixed, name))
                    self.assertIn("registry.gatus = null;", fixed)
                    self.assertNotIn("# fixture", fixed)
        fixture["proposal"]["candidate"]["source"] = equivalent
        fixture["proposal"]["attempt"] = 1
        denied = blood_fixture_turn("repair-fixture", fixture)
        self.assertEqual((denied["action"], denied["diagnostic"]), ("refuse", "Candidate is not bound to this failed deployment"))

    def test_serial_guard_accepts_reordered_safe_candidate_but_not_command_drift(self):
        fixture = timeout_fixture()
        original = '''{ pkgs, serial, ... }: {
  systemd.services.note4c-voice = {
    wantedBy = [ "multi-user.target" ];
    serviceConfig = {
      ExecStart = "fixture-voice";
      NoNewPrivileges = true;
    };
  };
}'''
        fixture["known_source"] = original
        fixture["jobs"]["jobs"][0]["log"] = "note4c-voice.service: /dev/amp-note4c-port/serial: ENOENT"
        scope = nuc_service_repair.scope(nuc_service_repair.VOICE, original, "absent-serial-device")
        candidate = scope | {"source": nuc_service_repair.HEADER + '''  systemd.paths.note4c-voice = {
    pathConfig.PathExists = serial;
    wantedBy = [ "multi-user.target" ];
  };
  systemd.services.note4c-voice = {
    serviceConfig = {
      NoNewPrivileges = true;
      ExecStart = "fixture-voice";
      ExecCondition = "${pkgs.coreutils}/bin/test -e ${serial}";
    };
  };
}'''}
        fixture["proposal"]["candidate"] = candidate
        fixed, name = nuc_service_repair.admit(original, scope, candidate)
        result = blood_fixture_turn("repair-fixture", fixture)
        self.assertEqual((result["action"], result["source"], result["name"]), ("admit", fixed, name))
        candidate["source"] = candidate["source"].replace("fixture-voice", "changed-voice")
        with self.assertRaisesRegex(ValueError, "Candidate changes more than"):
            nuc_service_repair.admit(original, scope, candidate)
        denied = blood_fixture_turn("repair-fixture", fixture)
        self.assertEqual(denied["diagnostic"], "Candidate changes more than the admitted service repair")

    def test_no_exact_source_bypass_when_parser_is_unavailable(self):
        result = subprocess.run([FIXTURE_BINARY, "repair-fixture"], input=json.dumps(timeout_fixture()),
                                env={"PATH": "/nonexistent"}, text=True, capture_output=True, timeout=10, check=True)
        response = json.loads(result.stdout)
        self.assertEqual(response["action"], "refuse")
        self.assertEqual(response["diagnostic"], "Source could not be parsed; expression and evaluator output suppressed")
        self.assertEqual(response["source"], "")

    def test_mixed_host_scope_does_not_export_unrelated_source(self):
        fixture = timeout_fixture()
        fixture["known_source"] = '''{ ... }: {
  other = "https://fixture.invalid/unrelated";
  appleHealthSync = {
    enable = true;
  };
}'''
        fixture["jobs"]["jobs"][0]["log"] = "protected unit gatus.service would change; refusing activation"
        response = blood_fixture_turn("repair-fixture", fixture | {"command": "service-scope"})
        expected = nuc_service_repair.scope("hosts/nuc/default.nix", fixture["known_source"], "protected-gatus-change")
        self.assertEqual({key: response[key] for key in expected}, expected)
        self.assertNotIn("unrelated", response["source"])
        fixed = expected["source"].replace("    enable = true;", "    registry.gatus = null;\n    enable = true;")
        fixture["proposal"]["candidate"] = expected | {"source": fixed}
        admitted = blood_fixture_turn("repair-fixture", fixture)
        self.assertEqual(admitted["action"], "admit")
        self.assertEqual(admitted["source"], fixture["known_source"].replace("    enable = true;", "    registry.gatus = null;\n    enable = true;"))

    def test_verified_service_repair_can_name_only_the_exact_admitted_change(self):
        with tempfile.TemporaryDirectory(dir=FIXTURE_BINARY.parent) as temporary:
            root = Path(temporary)
            before = {"main": SHA, "source": TIMEOUT_ORIGINAL, "latest_attempt": 2}
            after = {"main": MOVED, "source": TIMEOUT_FIXED, "latest_attempt": 2}
            host = {"event": "Drive", "readback": after}
            child = REPAIR_RUN | {"id": 70, "head_sha": MOVED, "display_title": f"Check NUC probe {MOVED}",
                                  "conclusion": "success"}
            dispatch = {"workflow_run_id": 70, "expected_sha": MOVED}
            job = {"name": "deploy", "conclusion": "success", "steps": [
                {"name": "Fetch, build, activate and verify on the NUC", "conclusion": "success"}]}
            proof = {"event": "HostProof", "readback": after, "dispatch": dispatch, "run": child,
                     "jobs": {"total_count": 1, "jobs": [job]}}
            case = {"admission": timeout_fixture(), "events": [
                {"event": "Drive", "readback": before},
                {"event": "CommitReadback", "readback": after | {"commit": MOVED, "parent": SHA}},
                host, {"event": "DispatchAccepted", "readback": after, "dispatch": dispatch},
                proof, host | {"readback": after | {"source": "drift"}}, host, host,
            ]}
            result = run_repair_release_fixture(root, case)
            self.assertEqual([row["write"] for row in result["writes"]], ["PublishSource", "HostDispatch", "RememberRepair"])
            self.assertEqual(result["results"][5]["write"], "NoWrite")
            record = result["writes"][-1]
            before_digest = sha256(TIMEOUT_ORIGINAL.encode()).hexdigest()
            after_digest = sha256(TIMEOUT_FIXED.encode()).hexdigest()
            name = f"extend-service-start-timeout-{after_digest[:12]}"
            self.assertEqual(record["path"], f".github/incident-pi-repairs/{name}.json")
            self.assertEqual(json.loads(record["source"]), {"name": name, "path": TIMEOUT_PATH, "source": SHA,
                                                          "repair": MOVED, "before": before_digest, "after": after_digest,
                                                          "failedRun": 42})
            new_head = "c" * 40
            ack = {"event": "RecordReadback", "readback": after | {"main": new_head, "commit": new_head, "parent": MOVED}}
            self.assertEqual(run_repair_release_fixture(root, case | {"events": [ack]})["journal"]["phase"], "RememberUnknown")
            ack["readback"]["record"] = record["source"]
            self.assertEqual(run_repair_release_fixture(root, case | {"events": [ack]})["journal"]["phase"], "Finished")

    def test_lost_write_response_reconciliation_and_failed_repair_restore_exact_bytes(self):
        with tempfile.TemporaryDirectory(dir=FIXTURE_BINARY.parent) as temporary:
            root = Path(temporary)
            before = {"main": SHA, "source": TIMEOUT_ORIGINAL, "latest_attempt": 2}
            after = {"main": MOVED, "source": TIMEOUT_FIXED, "latest_attempt": 2}
            drive = {"event": "Drive", "readback": before}
            case = {"admission": timeout_fixture(), "events": [drive, drive]}
            first = run_repair_release_fixture(root, case)
            self.assertEqual([row["write"] for row in first["writes"]], ["PublishSource"])
            self.assertEqual(first["journal"]["phase"], "PublishUnknown")
            self.assertEqual(first["writes"][0]["expected_sha"], SHA)
            self.assertEqual(first["writes"][0]["source"], TIMEOUT_FIXED)

            readback = {"event": "CommitReadback", "readback": after | {"commit": MOVED, "parent": SHA}}
            host = {"event": "Drive", "readback": after}
            dispatch = {"workflow_run_id": 70, "expected_sha": MOVED}
            accepted = {"event": "DispatchAccepted", "readback": after, "dispatch": dispatch}
            child = REPAIR_RUN | {"id": 70, "head_sha": MOVED, "display_title": f"Check NUC probe {MOVED}"}
            job = {"name": "deploy", "conclusion": "failure", "steps": [
                {"name": "Fetch, build, activate and verify on the NUC", "conclusion": "failure"}]}
            proof = {"event": "RecoveryProof", "readback": after, "dispatch": dispatch, "run": child,
                     "jobs": {"total_count": 1, "jobs": [job | {"log": "repair_rollback=verified_previous_closure"}]}}
            events = [readback, host, host, proof, accepted, proof | {"run": child | {"id": 71}}, proof, host, host]
            final = run_repair_release_fixture(root, case | {"events": events})
            self.assertEqual([row["write"] for row in final["writes"]], ["PublishSource", "HostDispatch", "RestoreSource"])
            self.assertEqual(final["writes"][1]["payload"], {"ref": "main", "return_run_details": True,
                                                          "inputs": {"operation": "repair-service", "expected_sha": MOVED}})
            self.assertEqual(final["results"][3]["write"], "NoWrite")  # No child receipt yet.
            self.assertEqual(final["results"][5]["phase"], "HostUnknown")  # Wrong child.
            self.assertEqual(final["journal"]["phase"], "RestoreUnknown")
            self.assertEqual(final["writes"][-1], {"write": "RestoreSource", "expected_sha": MOVED,
                                                   "source": TIMEOUT_ORIGINAL, "path": TIMEOUT_PATH})
            restored = "c" * 40
            ack = {"event": "RestoreReadback", "readback": before | {"main": restored, "commit": restored, "parent": MOVED}}
            self.assertEqual(run_repair_release_fixture(root, case | {"events": [ack]})["journal"]["phase"], "Finished")


if __name__ == "__main__":
    unittest.main()
