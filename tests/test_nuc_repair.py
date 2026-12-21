import hashlib
import io
import json
import os
import unittest
from unittest.mock import MagicMock, patch
from pathlib import Path
from urllib.error import HTTPError, URLError

from scripts.nuc_repair import (BAD, GOOD, HEALTH, WORKFLOW, PendingHostCheck, candidate,
                                check_host, main, notify, restore_source, release, release_service, replay)
from scripts.nuc_service_repair import HOST, VOICE, HEADER, scope, admit


class RepairTest(unittest.TestCase):
    def setUp(self):
        self.before = (Path(__file__).resolve().parents[1] / WORKFLOW).read_text()
        self.assertEqual(self.before.count(GOOD), 1)
        self.sha = "a" * 40
        self.proposal = dict(fix="zsh-probe-rc", run=42, attempt=2, base=self.sha)
        self.run_data = dict(id=42, run_attempt=2, head_branch="main", head_sha=self.sha,
                             head_repository={"full_name": "edmundmiller/dotfiles"}, path=WORKFLOW,
                             display_title=f"Deploy NUC {self.sha}", event="workflow_dispatch",
                             conclusion="failure", status="completed")
        self.inputs = dict(enabled="probe-only", run=self.run_data, failed_steps=[HEALTH], main=self.sha,
                           source=self.before.replace(GOOD, BAD))

    def test_verified_successful_rerun_dismisses_old_work_before_proposal_or_release(self):
        recovered = self.run_data | dict(run_attempt=3, conclusion="success")
        passed = ["Fetch, build, activate and verify on the NUC", HEALTH,
                  "Verify HA-runtime Notion receiver after activation", "Record deployed revision"]
        for command in ("propose", "release"):
            with (self.subTest(command=command),
                  patch.dict(os.environ, GITHUB_EVENT_PATH="event.json"),
                  patch.object(Path, "read_text", return_value=json.dumps({"workflow_run": self.run_data})),
                  patch("scripts.nuc_repair.api", return_value=recovered),
                  patch("scripts.nuc_repair.steps", return_value=passed),
                  patch("scripts.nuc_repair.notify", side_effect=AssertionError("Unexpected model request")),
                  patch("scripts.nuc_repair.source_at", side_effect=AssertionError("Unexpected source read")),
                  patch("scripts.nuc_repair.publish", side_effect=AssertionError("Unexpected write"))):
                main(command)

    def test_stale_attempt_still_needs_matching_identity_and_verified_deployment_recovery(self):
        recovered = self.run_data | dict(run_attempt=3, conclusion="success")
        passed = ["Fetch, build, activate and verify on the NUC", HEALTH,
                  "Verify HA-runtime Notion receiver after activation", "Record deployed revision"]
        for run, successes in [
            (recovered | dict(status="in_progress", conclusion=None), passed),
            (recovered | dict(conclusion="failure"), passed),
            (recovered | dict(run_attempt=1), passed),
            (recovered | dict(id=43), passed),
            (recovered | dict(head_sha="b" * 40), passed),
            (recovered | dict(head_branch="other"), passed),
            (recovered | dict(head_repository={"full_name": "other/repo"}), passed),
            (recovered | dict(path=".github/workflows/nuc-rollout.yml"), passed),
            (recovered | dict(event="schedule"), passed),
            (recovered | dict(display_title="Inspect HA " + self.sha), passed),
            *[(recovered, [step for step in passed if step != missing]) for missing in passed],
        ]:
            with (self.subTest(run=run, successes=successes),
                  patch.dict(os.environ, GITHUB_EVENT_PATH="event.json"),
                  patch.object(Path, "read_text", return_value=json.dumps({"workflow_run": self.run_data})),
                  patch("scripts.nuc_repair.api", return_value=run),
                  patch("scripts.nuc_repair.steps", return_value=successes)):
                with self.assertRaisesRegex(ValueError, "Superseded attempt"):
                    main("propose")

    def test_recovery_read_failure_and_post_release_escalation_remain_visible(self):
        recovered = self.run_data | dict(run_attempt=3, conclusion="success")
        with (patch.dict(os.environ, GITHUB_EVENT_PATH="event.json"),
              patch.object(Path, "read_text", return_value=json.dumps({"workflow_run": self.run_data})),
              patch("scripts.nuc_repair.api", return_value=recovered),
              patch("scripts.nuc_repair.steps", side_effect=ValueError("Incomplete run evidence"))):
            with self.assertRaisesRegex(ValueError, "Incomplete run evidence"):
                main("propose")
        with (patch.dict(os.environ, GITHUB_EVENT_PATH="event.json"),
              patch.object(Path, "read_text", return_value=json.dumps({"workflow_run": self.run_data})),
              patch("scripts.nuc_repair.api", side_effect=AssertionError("Do not dismiss uncertain writes")),
              patch("scripts.nuc_repair.notify", return_value="accepted")):
            self.assertEqual(main("escalate"), "accepted")

    def test_busy_unclaimed_proposal_waits_then_gets_one_bound_candidate(self):
        token, response = MagicMock(), MagicMock()
        token.__enter__.return_value = io.StringIO('{"value":"synthetic-token"}')
        response.__enter__.return_value.read.return_value = json.dumps(self.proposal).encode()
        busy = HTTPError("https://issues.invalid/nuc", 503, "Busy",
                         {"Retry-After": "15", "x-incident-pi-admission": "unclaimed"}, None)
        with (patch.dict(os.environ, ACTIONS_ID_TOKEN_REQUEST_URL="https://token.invalid?request=1",
                         ACTIONS_ID_TOKEN_REQUEST_TOKEN="synthetic-token"),
              patch("scripts.nuc_repair.urlopen", side_effect=[token, busy, response]) as send,
              patch("scripts.nuc_repair.time.sleep")):
            self.assertEqual(notify("probe", self.run_data), self.proposal)
        self.assertEqual(send.call_args_list[1].args[0].data, send.call_args_list[2].args[0].data)

    def test_busy_wait_is_bounded_and_unknown_or_claimed_outcomes_never_retry(self):
        busy = lambda: HTTPError("https://issues.invalid/nuc", 503, "Busy",
                                 {"Retry-After": "15", "x-incident-pi-admission": "unclaimed"}, None)
        for action, failures in [
            ("probe", [busy() for _ in range(9)]),
            ("probe", [HTTPError("https://issues.invalid/nuc", 503, "Unavailable", {}, None)]),
            ("probe", [HTTPError("https://issues.invalid/nuc", 503, "Unknown", {"Retry-After": "15"}, None)]),
            ("probe", [HTTPError("https://issues.invalid/nuc", 409, "Claimed", {}, None)]),
            ("probe", [HTTPError("https://issues.invalid/nuc", 500, "Unknown", {"Retry-After": "15"}, None)]),
            ("probe", [URLError("Dispatch outcome unknown")]),
            ("escalate", [busy()]),
        ]:
            token = MagicMock()
            token.__enter__.return_value = io.StringIO('{"value":"synthetic-token"}')
            with (self.subTest(action=action, failures=failures),
                  patch.dict(os.environ, ACTIONS_ID_TOKEN_REQUEST_URL="https://token.invalid?request=1",
                             ACTIONS_ID_TOKEN_REQUEST_TOKEN="synthetic-token"),
                  patch("scripts.nuc_repair.urlopen", side_effect=[token, *failures]) as send,
                  patch("scripts.nuc_repair.time.sleep")):
                with self.assertRaises(URLError):
                    notify(action, self.run_data)
                self.assertEqual(send.call_count, 1 + len(failures))

    def test_failed_readback_reverts_only_the_published_probe(self):
        original = self.inputs["source"]
        replay(self.before, original)
        repair, rollback = "b" * 40, "c" * 40
        with (patch("scripts.nuc_repair.check_host", side_effect=[None, ValueError("unhealthy")]),
              patch("scripts.nuc_repair.api", return_value=self.run_data),
              patch("scripts.nuc_repair.publish", side_effect=[repair, rollback]) as publish,
              patch("scripts.nuc_repair.head", side_effect=[repair, rollback]),
              patch("scripts.nuc_repair.source_at", side_effect=[self.before, original])):
            with self.assertRaisesRegex(ValueError, "unhealthy"):
                release(self.sha, original, self.before, self.run_data)
            self.assertEqual([c.args[:2] for c in publish.call_args_list], [(self.sha, self.before), (repair, original)])

    def test_no_write_when_generation_is_stale(self):
        with (patch("scripts.nuc_repair.check_host", side_effect=ValueError("stale")),
              patch("scripts.nuc_repair.publish") as publish):
            with self.assertRaisesRegex(ValueError, "stale"):
                release(self.sha, self.inputs["source"], self.before, self.run_data)
            publish.assert_not_called()

    def test_only_exact_regression_and_exact_restore(self):
        fixed = candidate(self.proposal, **self.inputs)
        self.assertEqual(fixed, self.before)
        receipt = dict(enabled="probe-only", main="b" * 40, repair="b" * 40,
                       parent=self.inputs["source"], current=fixed)
        self.assertEqual(restore_source(**receipt), self.inputs["source"])
        for drift in [dict(main="c" * 40), dict(current=fixed + "# drift"), dict(enabled="paused")]:
            with self.assertRaises(ValueError):
                restore_source(**(receipt | drift))

    def test_no_instructions_from_pi_or_stale_releases(self):
        for extra in [dict(attempt=1), dict(base="b" * 40), dict(patch="anything"), dict(fix="deploy")]:
            with self.assertRaises(ValueError):
                candidate(self.proposal | extra, **self.inputs)
        for drift in [dict(main="b" * 40), dict(source=self.before), dict(enabled=""),
                      dict(failed_steps=[HEALTH, "other"]), dict(run=self.run_data | dict(head_branch="test"))]:
            with self.assertRaises(ValueError):
                candidate(self.proposal, **(self.inputs | drift))

    def test_dashboard_repair_cannot_change_sync_or_expose_the_rest_of_the_host(self):
        original = '''{ config, ... }: {
  unrelated = "https://example.invalid/private-ping";
  appleHealthSync = {
    enable = true;
    pingUrlFile = config.age.secrets.ping.path;
    checkKey = "public-check-id";
  };
}'''
        request = scope(HOST, original, "protected-gatus-change")
        self.assertNotIn("private-ping", request["source"])
        proposed = request | dict(source=request["source"].replace("    enable = true;",
                          "    enable = true;\n    registry = { gatus = null; };"))
        fixed, name = admit(original, request, proposed)
        self.assertEqual(fixed, original.replace("    enable = true;", "    registry.gatus = null;\n    enable = true;"))
        self.assertTrue(name.startswith("defer-dashboard-entry-"))
        for extra in [proposed["source"].replace("enable = true", "enable = false"),
                      proposed["source"].replace('"public-check-id"', '"different-check"'),
                      proposed["source"].replace("gatus = null", "gatus = false")]:
            with self.assertRaises(ValueError):
                admit(original, request, proposed | dict(source=extra))
        with self.assertRaises(ValueError):
            scope(HOST, fixed, "protected-gatus-change")
        with self.assertRaises(ValueError):
            scope(HOST, original)

    def test_device_repair_keeps_commands_credentials_and_restrictions_identical(self):
        unit = '''  systemd.services.note4c-voice = {
    wantedBy = [ "multi-user.target" ];
    serviceConfig = {
      ExecStart = "immutable-voice-command";
      LoadCredential = [ "provider:/run/agenix/provider" ];
      DevicePolicy = "closed";
    };
  };'''
        original = '{ pkgs, serial, ... }: {\n' + unit + '\n}'
        request = scope(VOICE, original, "absent-serial-device")
        changed = '''  systemd.services.note4c-voice = {
    serviceConfig = {
      ExecStart = "immutable-voice-command";
      ExecCondition = "${pkgs.coreutils}/bin/test -e ${serial}";
      LoadCredential = [ "provider:/run/agenix/provider" ];
      DevicePolicy = "closed";
    };
  };
  systemd.paths.note4c-voice = {
    pathConfig.PathExists = serial;
    wantedBy = [ "multi-user.target" ];
  };'''
        proposed = request | dict(source=HEADER + changed + '\n}')
        fixed, name = admit(original, request, proposed)
        self.assertIn('pathConfig.PathExists = serial;', fixed)
        self.assertNotIn('    wantedBy', fixed.split('systemd.paths')[0])
        self.assertTrue(name.startswith("wait-for-serial-device-"))
        for extra in [proposed["source"].replace("immutable-voice-command", "different-command"),
                      proposed["source"].replace('"closed"', '"auto"'),
                      proposed["source"].replace("provider:/run/agenix/provider", "provider:/other")]:
            with self.assertRaises(ValueError):
                admit(original, request, proposed | dict(source=extra))
        with self.assertRaises(ValueError):
            scope(VOICE, fixed, "absent-serial-device")
        with self.assertRaises(ValueError):
            scope(VOICE, original)

    def test_unknown_module_gets_a_sandbox_without_inheriting_release_authority(self):
        request = scope("modules/services/example/default.nix", "{}")
        self.assertEqual(request["observation"], "build-or-activation-failure")
        with self.assertRaisesRegex(ValueError, "no independent release policy"):
            admit("{}", request, request | dict(source="{ enable = true; }"))
        for path in ["modules/services/hass/default.nix", "../default.nix", "modules/services/auth.nix"]:
            with self.assertRaises(ValueError):
                scope(path, "{}")

    def test_startup_timeout_preserves_the_service_and_keeps_a_finite_bound(self):
        path = "modules/services/example/default.nix"
        original = '''{ ... }: {
  systemd.services.example = {
    wantedBy = [ "multi-user.target" ];
    serviceConfig = {
      ExecStart = "immutable-command";
      TimeoutStartSec = 45;
      NoNewPrivileges = true;
    };
  };
}'''
        for before, after in [(1, 30), (45, 90), (119, 120)]:
            source = original.replace("= 45;", f"= {before};")
            request = scope(path, source, "service-start-timeout")
            changed = source.replace(f"= {before};", f"= {after};")
            fixed, name = admit(source, request, request | dict(source=changed))
            self.assertEqual(fixed, changed)
            self.assertTrue(name.startswith("extend-service-start-timeout-"))
        request = scope(path, original, "service-start-timeout")
        changed = original.replace("= 45;", "= 90;")
        for unsafe in [changed.replace("immutable-command", "different-command"),
                       changed.replace("NoNewPrivileges = true", "NoNewPrivileges = false"),
                       changed.replace("= 90;", "= 0;"), changed.replace("= 90;", "= 900;")]:
            with self.assertRaises(ValueError):
                admit(original, request, request | dict(source=unsafe))
        for source in [original.replace("= 45;", "= 120;"), original.replace("= 45;", "= 0;"),
                       original.replace("ExecStart =", 'Type = "oneshot"; ExecStart =')]:
            with self.assertRaises(ValueError):
                scope(path, source, "service-start-timeout")

    def test_service_release_names_only_verified_fixes_and_never_races_uncertain_recovery(self):
        original = '''{ ... }: {
  appleHealthSync = {
    enable = true;
  };
}'''
        request = scope(HOST, original, "protected-gatus-change")
        candidate_source = request["source"].replace("enable = true;", "enable = true; registry.gatus = null;")
        proposal = dict(fix="sandbox", run=42, attempt=2, base=self.sha,
                        candidate=request | dict(source=candidate_source))
        for result in (None, ValueError("unhealthy"), PendingHostCheck("unfinished")):
            with self.subTest(result=type(result).__name__):
                state = dict(head=self.sha, files={HOST: original})
                writes = []

                def publish(expected, text, title, path=WORKFLOW):
                    self.assertEqual(expected, state["head"])
                    state["head"] = ("b" if not writes else "c") * 40
                    state["files"][path] = text
                    writes.append(path)
                    return state["head"]

                with (patch("scripts.nuc_repair.service_scope", return_value=request),
                      patch("scripts.nuc_repair.api", return_value=self.run_data),
                      patch("scripts.nuc_repair.head", side_effect=lambda: state["head"]),
                      patch("scripts.nuc_repair.source_at", side_effect=lambda sha, path=WORKFLOW: state["files"][path]),
                      patch("scripts.nuc_repair.publish", side_effect=publish),
                      patch("scripts.nuc_repair.check_host", side_effect=result)):
                    if result:
                        with self.assertRaises(type(result)):
                            release_service(self.run_data, proposal)
                    else:
                        release_service(self.run_data, proposal)
                if result is None:
                    self.assertEqual(len(writes), 2)
                    record = json.loads(state["files"][writes[-1]])
                    self.assertEqual(record["repair"], "b" * 40)
                    self.assertEqual(record["after"], hashlib.sha256(state["files"][HOST].encode()).hexdigest())
                elif isinstance(result, PendingHostCheck):
                    self.assertEqual(writes, [HOST])
                    self.assertNotEqual(state["files"][HOST], original)
                else:
                    self.assertEqual(writes, [HOST, HOST])
                    self.assertEqual(state["files"][HOST], original)

    def test_failed_host_job_needs_confirmed_recovery_before_source_restoration(self):
        completed = dict(status="completed", conclusion="failure", head_sha=self.sha)
        for conclusion, log, expected in [("skipped", "", ValueError), ("failure", "", PendingHostCheck),
                                          ("failure", "repair_rollback=verified_previous_closure", ValueError)]:
            with (patch("scripts.nuc_repair.api", side_effect=[{"workflow_run_id": 123}, completed]),
                  patch("scripts.nuc_repair.jobs", return_value=[dict(id=1, steps=[dict(
                      name="Fetch, build, activate and verify on the NUC", conclusion=conclusion)])]),
                  patch("scripts.nuc_repair.job_log", return_value=log)):
                with self.assertRaises(expected):
                    check_host(self.sha, "repair-service")
