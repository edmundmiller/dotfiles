"""Real CLI/receipt and workflow shell tests; only GitHub and sleep are simulated."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
import io
import json
import os
from pathlib import Path
import re
import runpy
import socket
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError
from urllib.request import urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/nuc_shipping.py"
SHA = "a" * 40
CI_SUCCESS = {
    "id": 41,
    "run_attempt": 2,
    "path": ".github/workflows/ci.yml",
    "head_sha": SHA,
    "head_branch": "main",
    "event": "push",
    "status": "completed",
    "conclusion": "success",
}

GITHUB_STUB = r"""
import json, os, sys
from pathlib import Path
from urllib.parse import urlparse, parse_qs
root = Path(os.environ["GITHUB_FIXTURE"])
state = json.loads((root / "github.json").read_text())
args = sys.argv[1:]
assert args[0] == "api", args
endpoint = args[1]
path = urlparse(endpoint).path
query = parse_qs(urlparse(endpoint).query)
if state.get("auth_error"):
    sys.exit("authentication unavailable")
if path == "user":
    result = {"login": "shipper"}
elif path.endswith("git/ref/heads/main"):
    if "--jq" in args:
        print(state["main"])
        sys.exit(0)
    result = {"object": {"sha": state["main"]}}
elif path.endswith("ci.yml/runs"):
    # Request submission must not look up CI; only the workflow may do so.
    assert os.environ.get("WORKFLOW_TEST") == "1"
    assert query == {"branch": ["main"], "event": ["push"],
                     "head_sha": ["a" * 40], "per_page": ["1"]}
    counter = root / "ci_reads"
    index = int(counter.read_text()) if counter.exists() else 0
    counter.write_text(str(index + 1))
    responses = state["ci_responses"]
    result = responses[min(index, len(responses) - 1)]
elif path.endswith("deploy-nuc.yml/dispatches"):
    payload = json.load(sys.stdin)
    preserve = state.get("ha_reload") or state.get("preserve_ha")
    inputs = {"expected_sha": "a" * 40, "preserve_ha": "true" if preserve else "false"}
    if state.get("ha_reload"):
        inputs["operation"] = "ha-reload"
    if state.get("orb_pilot"):
        inputs["orb_pilot"] = "true"
    if state.get("recover_orb_pilot"):
        inputs["recover_orb_pilot"] = "true"
    if state.get("ha_monitor"):
        inputs["ha_monitor"] = "true"
    assert payload == {"ref": "main", "inputs": inputs}
    with (root / "dispatches").open("a") as out:
        out.write(json.dumps(payload) + "\n")
    if state.get("kill_owner"):
        import signal
        os.kill(os.getppid(), signal.SIGKILL)
    if state.get("dispatch_error"):
        sys.exit("connection lost after possible acceptance")
    sys.exit(0)
elif path.endswith("deploy-nuc.yml/runs"):
    result = [{"workflow_runs": state.get("deploy_runs", [])}]
else:
    sys.exit("unexpected endpoint " + endpoint)
print(json.dumps(result))
"""


class NucShippingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.receipt = self.root / "receipt.json"
        self.receipt.write_text(
            json.dumps(
                {
                    "schemaVersion": 2,
                    "status": "active",
                    "authority": {"mode": "full"},
                    "closeout": {"evidence": {"keep": 17}},
                }
            )
        )
        self.github = {"main": SHA, "ci_responses": [{"workflow_runs": []}]}
        self.save_github()
        stub = self.root / "gh"
        stub.write_text(f"#!{sys.executable}\n" + GITHUB_STUB)
        stub.chmod(0o755)
        self.env = os.environ | {
            "PATH": f"{self.root}{os.pathsep}{os.environ['PATH']}",
            "GITHUB_FIXTURE": str(self.root),
        }

    def save_github(self):
        (self.root / "github.json").write_text(json.dumps(self.github))

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--receipt", str(self.receipt), *args],
            env=self.env,
            capture_output=True,
            text=True,
            timeout=10,
        )

    def request(self, *args):
        return self.cli(
            "request",
            "--sha",
            SHA,
            "--thread",
            "owner-thread",
            "--deployment-authority",
            "explicit deployment authorization",
            *args,
        )

    def test_retired_domain_reload_refuses_before_receipt_or_dispatch(self):
        self.github["ha_reload"] = True
        self.save_github()
        before = self.receipt.read_bytes()
        for option in ([], ["--orb-pilot"], ["--ha-monitor"], ["--no-deploy"]):
            result = self.request("--ha-reload", *option)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Family Ops Alchemy", result.stderr)
        self.assertEqual(self.receipt.read_bytes(), before)
        self.assertFalse((self.root / "dispatches").exists())

    def test_legacy_domain_revision_gate_still_checks_exact_ci(self):
        self.github.update(main="b" * 40, ha_reload=True, ci_responses=[{"workflow_runs": [CI_SUCCESS]}])
        self.save_github()
        env_file = self.root / "github-env"
        self.env.update(OPERATION="ha-reload", EXPECTED_SHA=SHA, GITHUB_ENV=str(env_file))
        gate = self.workflow_shell(
            "Require requested deployment revision", setup=f"DEPLOY_SHA={self.github['main']}\n"
        )
        self.assertEqual(gate.returncode, 0, gate.stderr)
        self.assertEqual(env_file.read_text(), f"DEPLOY_SHA={SHA}\n")
        for step in ("Wait for exact-main CI in GitHub", "Require successful main CI for this exact commit"):
            result = self.workflow_shell(step)
            self.assertEqual(result.returncode, 0, result.stderr)
        self.github["ci_responses"] = [{"workflow_runs": [CI_SUCCESS | {"conclusion": "failure"}]}]
        self.save_github()
        self.assertNotEqual(self.workflow_shell("Require successful main CI for this exact commit").returncode, 0)

    def test_retired_workflow_and_direct_reload_refuse(self):
        workflow = (ROOT / ".github/workflows/deploy-nuc.yml").read_text()
        self.assertNotIn("modules/services/hass/dashboard.yaml", workflow)
        self.assertNotIn("lovelace/config", workflow)
        result = self.workflow_shell("Refuse retired dotfiles HA reload")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Family Ops Alchemy", result.stderr)
        result = subprocess.run(
            ["bash", "scripts/nuc-ha-reload.sh", SHA],
            cwd=ROOT, capture_output=True, text=True, env=self.env, timeout=10,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Family Ops Alchemy", result.stderr)

    def test_request_before_ci_and_concurrent_replay_submit_once(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.request(), range(2)))
        for result in results:
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len((self.root / "dispatches").read_text().splitlines()), 1)
        self.assertFalse((self.root / "ci_reads").exists())
        receipt = json.loads(self.receipt.read_text())
        self.assertEqual(receipt["closeout"]["evidence"], {"keep": 17})
        self.assertEqual(receipt["status"], "active")
        self.assertEqual(receipt["nucShipping"]["state"], "dispatched")
        self.assertNotEqual(self.request("--no-deploy").returncode, 0)

    def test_pilot_checks_are_opt_in_and_cannot_change_on_replay(self):
        self.github["orb_pilot"] = True
        self.save_github()
        result = self.request("--orb-pilot")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)["orbPilot"])
        self.assertEqual(self.request("--orb-pilot").returncode, 0)
        self.assertNotEqual(self.request().returncode, 0)
        requests = (self.root / "dispatches").read_text().splitlines()
        self.assertEqual(len(requests), 1)
        self.assertEqual(json.loads(requests[0])["inputs"]["orb_pilot"], "true")

    def test_pilot_recovery_requires_checks_and_cannot_change_on_replay(self):
        self.assertNotEqual(self.request("--recover-orb-pilot").returncode, 0)
        self.assertFalse((self.root / "dispatches").exists())
        self.github.update(orb_pilot=True, recover_orb_pilot=True)
        self.save_github()
        result = self.request("--orb-pilot", "--recover-orb-pilot")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)["recoverOrbPilot"])
        self.assertNotEqual(self.request("--orb-pilot").returncode, 0)
        self.assertEqual(
            self.request("--orb-pilot", "--recover-orb-pilot").returncode, 0
        )
        self.assertEqual(len((self.root / "dispatches").read_text().splitlines()), 1)

    def test_ha_monitor_setup_is_opt_in_and_cannot_change_on_replay(self):
        self.github["ha_monitor"] = True
        self.save_github()
        result = self.request("--ha-monitor")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)["haMonitor"])
        self.assertNotEqual(self.request().returncode, 0)
        self.assertEqual(self.request("--ha-monitor").returncode, 0)
        self.assertEqual(len((self.root / "dispatches").read_text().splitlines()), 1)

    def test_full_deploy_allows_ha_restart_by_default(self):
        result = self.request()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(json.loads(result.stdout)["preserveHa"])
        self.assertNotEqual(self.request("--preserve-ha").returncode, 0)
        self.assertEqual(len((self.root / "dispatches").read_text().splitlines()), 1)

    def test_explicit_ha_continuity_cannot_be_dropped_on_replay(self):
        self.github["preserve_ha"] = True
        self.save_github()
        result = self.request("--preserve-ha")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)["preserveHa"])
        self.assertNotEqual(self.request().returncode, 0)
        self.assertEqual(self.request("--preserve-ha").returncode, 0)
        self.assertEqual(len((self.root / "dispatches").read_text().splitlines()), 1)

    def test_no_deploy_is_offline_and_cannot_be_rearmed_by_replay(self):
        self.github["auth_error"] = True
        self.save_github()
        result = self.cli(
            "request", "--sha", SHA, "--thread", "owner-thread", "--no-deploy"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["state"], "skipped")
        self.assertNotEqual(self.request().returncode, 0)
        self.assertFalse((self.root / "dispatches").exists())

    def test_missing_authority_push_only_and_moved_main_reject_requests(self):
        result = self.cli("request", "--sha", SHA, "--thread", "owner-thread")
        self.assertNotEqual(result.returncode, 0)
        receipt = json.loads(self.receipt.read_text())
        receipt["authority"]["mode"] = "commit-push"
        self.receipt.write_text(json.dumps(receipt))
        self.assertNotEqual(self.request().returncode, 0)
        receipt["authority"]["mode"] = "full"
        self.receipt.write_text(json.dumps(receipt))
        self.github["main"] = "b" * 40
        self.save_github()
        self.assertNotEqual(self.request().returncode, 0)
        self.assertFalse((self.root / "dispatches").exists())

    def test_uncertain_dispatch_reconciles_raced_run_without_retry(self):
        self.github["dispatch_error"] = True
        self.save_github()
        self.assertNotEqual(self.request().returncode, 0)
        claim = json.loads(self.receipt.read_text())["nucShipping"]
        self.assertEqual(claim["state"], "dispatch_unknown")
        self.assertEqual(self.cli("reconcile").returncode, 0)
        match = {
            "id": 91,
            "display_title": f"Deploy NUC {SHA}",
            "actor": {"login": "shipper"},
            "event": "workflow_dispatch",
            "created_at": claim["dispatchStartedAt"],
            "head_sha": "b" * 40,
            "html_url": "https://github.com/edmundmiller/dotfiles/actions/runs/91",
        }
        self.github.update(main="b" * 40, deploy_runs=[match, match | {"id": 92}])
        self.save_github()
        self.cli("reconcile")
        self.assertNotIn(
            "deploymentRunId", json.loads(self.receipt.read_text())["nucShipping"]
        )
        self.github["deploy_runs"] = [
            match,
            match | {"actor": {"login": "other"}},
            match | {"created_at": "2000-01-01T00:00:00Z"},
            match | {"display_title": "Deploy NUC " + "c" * 40},
        ]
        self.save_github()
        self.assertEqual(self.cli("reconcile").returncode, 0)
        self.assertEqual(
            json.loads(self.receipt.read_text())["nucShipping"]["deploymentRunId"], 91
        )
        self.assertEqual(len((self.root / "dispatches").read_text().splitlines()), 1)

    def test_auth_failure_can_retry_but_process_death_preserves_dispatch_claim(self):
        self.github["auth_error"] = True
        self.save_github()
        self.assertNotEqual(self.request().returncode, 0)
        self.assertEqual(
            json.loads(self.receipt.read_text())["nucShipping"]["state"],
            "request_pending",
        )
        self.github.update(auth_error=False, kill_owner=True)
        self.save_github()
        self.assertLess(self.request().returncode, 0)
        self.assertEqual(
            json.loads(self.receipt.read_text())["nucShipping"]["state"],
            "dispatch_unknown",
        )
        self.assertEqual(self.request().returncode, 0)
        self.assertEqual(len((self.root / "dispatches").read_text().splitlines()), 1)

    def workflow_shell(self, step, setup="sleep() { :; };\n"):
        workflow = (ROOT / ".github/workflows/deploy-nuc.yml").read_text()
        shell = textwrap.dedent(
            workflow.split(f"      - name: {step}\n", 1)[1]
            .split("        run: |\n", 1)[1]
            .split("\n  deploy:", 1)[0]
            .split("      - ", 1)[0]
        )
        return subprocess.run(
            ["bash", "-c", setup + shell],
            env=self.env | {"WORKFLOW_TEST": "1", "DEPLOY_SHA": SHA},
            capture_output=True,
            text=True,
            # A hang guard, not a speed check on a loaded machine.
            timeout=120,
        )

    def test_email_check_probes_both_routes_with_zsh_readonly_status(self):
        setup = '''
            tailscale() {
                # The NUC login shell reserves status. Run just the route checks.
                if [[ $3 == *" compare "* ]]; then echo '{"passed":true,"unreachable_devices":[]}'; return; fi
                readonly status=0
                curl() { echo "${!#}"; [[ ${!#} != "$FAIL_URL" ]] || return 22; }
                eval "${3#*no production events injected.*$'\\n'}"
            }
        ''' + f'export RUNNER_TEMP="{self.root}"\n'
        routes = [f"http://127.0.0.1:{port}/health" for port in (8084, 8124)]
        for failed in ["", *routes]:
            with self.subTest(failed=failed):
                self.env["FAIL_URL"] = failed
                result = self.workflow_shell(
                    "Verify HA-runtime email receiver after activation", setup=setup
                )
                self.assertEqual(result.returncode, 22 if failed else 0, result.stderr)
                self.assertEqual(result.stdout.splitlines(), routes)

    def test_notion_check_accepts_a_delivered_open_incident(self):
        setup = """
            tailscale() {
                # Skip the later schema read and the host metadata checks.
                [[ $3 != *"uv run"* ]] || return 0
                curl() { echo "$HEALTH"; }
                eval "set -e; curl -fsS${3#*curl -fsS}"
            }
        """
        for pending, errors, age, used, code in (
            (0, 0, 0, 0, 0),
            (0, 0, 0, 1, 0),
            (1, 0, 0, 1, 5),
            (0, 1, 0, 1, 5),
            (0, 0, 9, 1, 5),
        ):
            with self.subTest(pending=pending, errors=errors, age=age, used=used):
                self.env["HEALTH"] = json.dumps(
                    {
                        "pending": pending,
                        "delivery_errors": errors,
                        "oldest_pending_seconds": age,
                        "queue_used": used,
                    }
                )
                result = self.workflow_shell(
                    "Verify HA-runtime Notion receiver after activation", setup=setup
                )
                self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                if code:
                    self.assertIn(f'"pending":{pending}', result.stderr)

    def test_ha_baseline_reaches_the_check_after_activation(self):
        reports = self.root / "reports"
        sudo = self.root / "sudo"
        # Run the real helper over a fake journal, with fresh reports for each call.
        sudo.write_text(f"#!{sys.executable}\n" + textwrap.dedent(f'''
            import datetime, json, os, subprocess, sys
            assert sys.argv[1:6] == ["-n", "uv", "run", "--no-project", "python"]
            future = (datetime.datetime.now(datetime.UTC) + datetime.timedelta(minutes=1)).isoformat()
            # DOWN lists entries as name or name:state; a bare name is an unreachable device.
            failures = [dict(domain="roomba", entry_id=item.split(":")[0],
                             state=(item.split(":") + ["setup_retry"])[1]) for item in os.environ["DOWN"].split()]
            open({str(reports)!r}, "w").write(json.dumps(dict(observed_at=future, checks=dict(
                integrations=dict(status="unhealthy", failures=failures)))))
            source = sys.stdin.read().replace("COMPARE_TIMEOUT = 360", "COMPARE_TIMEOUT = 0")
            sys.exit(subprocess.run([sys.executable, *sys.argv[6:]], input=source, text=True).returncode)
        '''))
        sudo.chmod(0o755)
        journalctl = self.root / "journalctl"
        journalctl.write_text(f"#!/bin/sh\ncat {reports}\n")
        journalctl.chmod(0o755)
        setup = f'''
            hostname() {{ echo nuc; }}
            tailscale() {{
                if [[ $3 == *"python - "* ]]; then bash -c "$3"; return; fi
                printf 'gatus:8084 HTTP %s\\nha-monitor:8124 HTTP %s\\n' $PROBES
                [[ $PROBES == "200 200" ]] || return 22
            }}
            export -f hostname tailscale
            export RUNNER_TEMP="{self.root}"
        '''
        check = "Verify HA-runtime email receiver after activation"
        # Without a baseline, an unreachable device only warns; a broken setup fails.
        for down, code in (("roomba purifier printer", 0), ("a:setup_error", 1)):
            with self.subTest(baseline=False, down=down):
                self.env.update(DOWN=down, PROBES="200 503")
                result = self.workflow_shell(check, setup=setup)
                self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                if not code:
                    self.assertIn("::warning::Home Assistant: 3 unreachable", result.stdout)
                    self.assertNotIn("purifier", result.stdout)
        self.env.update(DOWN="a:setup_error", PROBES="200 503")
        result = self.workflow_shell("Record HA failures that predate activation", setup=setup)
        self.assertEqual(result.returncode, 0, result.stderr)
        for down, probes, code in (
            ("a:setup_error", "200 503", 0),
            # Offline devices warn even when they drop off during the deploy.
            ("a:setup_error b c", "200 503", 0),
            ("a:setup_error b:setup_error", "200 503", 1),
            # A green answer can predate activation, so it still needs a new report.
            ("a:setup_error b:setup_error", "200 200", 1),
            # Home Assistant or its monitor not answering fails before any comparison.
            ("a", "503 503", 22),
            ("a", "200 000", 22),
        ):
            with self.subTest(down=down, probes=probes):
                self.env.update(DOWN=down, PROBES=probes)
                evidence = self.root / "health-reason"
                evidence.unlink(missing_ok=True)
                result = self.workflow_shell(check, setup=setup)
                self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                if code:
                    reason = {"503 503": "gatus_down", "200 000": "monitor_down"}.get(probes, "new_failures")
                    self.assertEqual(evidence.read_text().strip(), reason)
                else:
                    self.assertEqual("::warning::" in result.stdout, down == "a:setup_error b c")
                    self.assertFalse(evidence.exists())

    def test_ha_baseline_cannot_excuse_home_assistant_being_down(self):
        self.env.update(RUNNER_TEMP=str(self.root))
        setup = '''
            hostname() { echo nuc; }
            systemctl() { [[ $3 != "$INACTIVE" ]]; }
            curl() { [[ ${!#} == http://127.0.0.1:8123/manifest.json ]] && return 7; return 99; }
            export -f hostname systemctl curl
            tailscale() { bash -c "$3"; }
        '''
        for inactive in ("home-assistant.service", ""):
            self.env.update(INACTIVE=inactive)
            result = self.workflow_shell("Verify HA-runtime email receiver after activation", setup=setup)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertEqual((self.root / "health-reason").read_text().strip(), "ha_down")

    def test_fenced_rollout_requires_forwarder_and_runtime_monitor(self):
        self.env.update(RUNNER_TEMP=str(self.root), ROLLOUT="true")
        (self.root / "activate.log").write_text("ha_continuity=verified_nuc_home_release\n")
        setup = '''
            hostname() { echo nuc; }
            sudo() { [[ $MARKER == present ]]; }
            systemctl() {
                if [[ $1 == show ]]; then echo "$LOCAL_STATE"; return; fi
                [[ $3 != home-assistant.service && $3 != "$DOWN" ]]
            }
            curl() { [[ ${!#} == http://127.0.0.1:8123/manifest.json ]]; }
            export -f hostname sudo systemctl curl
            tailscale() {
                if [[ $3 == *" compare "* ]]; then echo '{"passed":true,"unreachable_devices":[]}'; return; fi
                bash -c "${3%%endpoints=*}"
            }
        '''
        for marker, state, down, success in (
            ("present", "inactive", "", True),
            ("missing", "inactive", "", False),
            ("present", "active", "", False),
            ("present", "inactive", "nuc-handoff-8123.socket", False),
            ("present", "inactive", "hass-health.timer", False),
        ):
            with self.subTest(marker=marker, state=state, down=down):
                self.env.update(MARKER=marker, LOCAL_STATE=state, DOWN=down)
                result = self.workflow_shell("Verify HA-runtime email receiver after activation", setup=setup)
                self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)

    def test_incident_lookback_is_bounded_before_host_access(self):
        sudo = self.root / "sudo"
        sudo.write_text(f"#!{sys.executable}\n" + textwrap.dedent('''
            import json, os, sys
            hours = os.environ["INCIDENT_SINCE_HOURS"]
            assert sys.argv[1:] == ["-n", "uv", "run", "--no-project", "python", "-", "incident", "--since-hours", hours]
            print(json.dumps({"lookback": int(hours)}))
        '''))
        sudo.chmod(0o755)
        setup = '''
            hostname() { echo nuc; }
            nixos-version() { echo retained-revision; }
            tailscale() {
                test "$1" = ssh && test "$2" = emiller@nuc.cinnamon-rooster.ts.net || return 98
                bash -c "$3"
            }
            export -f hostname nixos-version tailscale
        '''
        for hours in ("2", "24", "48", "49", "0", "48; false"):
            with self.subTest(hours=hours):
                self.env["INCIDENT_SINCE_HOURS"] = hours
                result = self.workflow_shell(
                    "Inspect labelled health routes and bounded incident journal", setup=setup
                )
                if hours in ("2", "24", "48"):
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(json.loads(result.stdout), {"lookback": int(hours)})
                else:
                    self.assertEqual(result.returncode, 64)
                    self.assertEqual(result.stdout, "")

    def test_workflow_waits_for_missing_and_running_ci_then_succeeds(self):
        self.github["ci_responses"] = [
            {"workflow_runs": []},
            {
                "workflow_runs": [
                    CI_SUCCESS
                    | {"run_attempt": 3, "status": "in_progress", "conclusion": None},
                    CI_SUCCESS,
                ]
            },
            {"workflow_runs": [CI_SUCCESS | {"run_attempt": 3}]},
        ]
        self.save_github()
        result = self.workflow_shell("Wait for exact-main CI in GitHub")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.root / "ci_reads").read_text(), "3")

    def test_workflow_rejects_bad_results_and_never_uses_old_success(self):
        for changed in (
            {"conclusion": "failure"},
            {"conclusion": "cancelled"},
            {"conclusion": "skipped"},
            {"head_sha": "b" * 40},
            {"event": "pull_request"},
            {"head_branch": "topic"},
            {"path": ".github/workflows/other.yml"},
            {"status": None},
        ):
            with self.subTest(changed=changed):
                self.github["ci_responses"] = [
                    {"workflow_runs": [CI_SUCCESS | changed, CI_SUCCESS]}
                ]
                self.save_github()
                self.assertNotEqual(
                    self.workflow_shell("Wait for exact-main CI in GitHub").returncode,
                    0,
                )
        for response in ({}, {"workflow_runs": None}):
            self.github["ci_responses"] = [response]
            self.save_github()
            self.assertNotEqual(
                self.workflow_shell("Wait for exact-main CI in GitHub").returncode, 0
            )

    def test_superseded_deploy_skips_host_without_failing_the_run(self):
        output = self.root / "github-output"
        self.env.update(OPERATION="deploy", GITHUB_OUTPUT=str(output))
        self.github["main"] = "b" * 40
        self.save_github()
        result = self.workflow_shell("Wait for exact-main CI in GitHub")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("main moved", result.stdout)
        self.assertEqual(output.read_text(), "superseded=true\n")
        self.assertFalse((self.root / "ci_reads").exists())
        self.github["main"] = "null"
        self.save_github()
        self.assertNotEqual(self.workflow_shell("Wait for exact-main CI in GitHub").returncode, 0)

    def test_main_moves_between_green_ci_and_deploy(self):
        step = "Require main to still match the authorized revision after CI"
        output = self.root / "github-output"
        self.env.update(OPERATION="deploy", GITHUB_OUTPUT=str(output))
        self.github["ci_responses"] = [{"workflow_runs": [CI_SUCCESS]}]
        self.save_github()
        self.assertEqual(self.workflow_shell("Wait for exact-main CI in GitHub").returncode, 0)
        self.assertEqual(self.workflow_shell(step).returncode, 0)
        self.assertEqual(output.read_text(), "operation=deploy\n")
        output.unlink()
        self.github["main"] = "b" * 40
        self.save_github()
        result = self.workflow_shell(step)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"main moved from {SHA} to {self.github['main']}", result.stdout)
        self.assertFalse(output.exists())
        workflow = (ROOT / ".github/workflows/deploy-nuc.yml").read_text()
        downstream = workflow.split(f"- name: {step}\n", 1)[1]
        self.assertNotRegex(downstream, r"if: .*inputs.operation == 'deploy'")
        admitted = "env.ROLLOUT == 'true' || steps.revision.outputs.operation != ''"
        self.assertEqual(downstream.count(f"if: {admitted}"), 2)
        self.assertIn(f"if: inputs.operation != 'open-wearables-review' && ({admitted})", downstream)
        self.assertIn("if: steps.revision.outputs.operation == 'open-wearables-review'", downstream)
        self.env["OPERATION"] = "ha-diagnostics"
        self.assertNotEqual(self.workflow_shell(step).returncode, 0)
        self.env["OPERATION"] = "ha-reload"
        self.assertEqual(self.workflow_shell(step).returncode, 0)
        self.assertEqual(output.read_text(), "operation=ha-reload\n")
        self.env["OPERATION"] = "deploy"
        self.github["main"] = "null"
        self.save_github()
        result = self.workflow_shell(step)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Invalid main revision", result.stderr)

    def test_workflow_timeout_and_post_wait_rerun_fail_closed(self):
        # Avoid starting Python twice per iteration while exercising the real
        # workflow loop and jq expression against a perpetually pending run.
        setup = r'''
sleep() { [[ "$*" == "30" ]] || return 1; printf x >> "$GITHUB_FIXTURE/sleeps"; }
gh() {
    if [[ "$*" == "api repos/edmundmiller/dotfiles/git/ref/heads/main --jq .object.sha" ]]; then
        printf '%s\n' "$DEPLOY_SHA"
    elif [[ "$*" == "api repos/edmundmiller/dotfiles/actions/workflows/ci.yml/runs?branch=main&event=push&head_sha=$DEPLOY_SHA&per_page=1" ]]; then
        printf x >> "$GITHUB_FIXTURE/ci_reads"
        printf '%s\n' '{"workflow_runs": []}'
    else
        echo "unexpected gh arguments: $*" >&2
        return 1
    fi
}
'''
        result = self.workflow_shell("Wait for exact-main CI in GitHub", setup=setup)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("timed out", result.stderr)
        self.assertEqual((self.root / "ci_reads").read_text(), "x" * 180)
        self.assertEqual((self.root / "sleeps").read_text(), "x" * 179)
        (self.root / "ci_reads").unlink()
        # The deploy job's original final check must reject a rerun starting
        # after the waiting job passed, and accept the positive control.
        self.github["main"] = SHA
        for status, conclusion, accepted in (
            ("completed", "success", True),
            ("in_progress", None, False),
            ("completed", "failure", False),
        ):
            self.github["ci_responses"] = [
                {
                    "workflow_runs": [
                        CI_SUCCESS | {"status": status, "conclusion": conclusion}
                    ]
                }
            ]
            self.save_github()
            result = self.workflow_shell(
                "Require successful main CI for this exact commit"
            )
            self.assertEqual(result.returncode == 0, accepted, result.stderr)

    def test_only_explicit_requests_can_reach_privileged_deployment(self):
        for requested, accepted in (
            (SHA, True),
            ("b" * 40, False),
            ("a" * 39, False),
            ("A" * 40, False),
            ("", False),
        ):
            with self.subTest(requested=requested):
                result = self.workflow_shell(
                    "Require requested deployment revision",
                    setup=f'export EXPECTED_SHA="{requested}"\n',
                )
                self.assertEqual(result.returncode == 0, accepted, result.stderr)
        workflow = (ROOT / ".github/workflows/deploy-nuc.yml").read_text()
        triggers = workflow.split("on:\n", 1)[1].split("permissions:", 1)[0]
        self.assertIn("workflow_dispatch:", triggers)
        for automatic in ("workflow_run:", "push:", "schedule:", "pull_request:"):
            self.assertNotIn(automatic, triggers)
        waiting, deployment = workflow.split("\n  deploy:\n", 1)
        for privileged in (
            "id-token: write",
            "environment: nuc",
            "uses: actions/checkout",
            "uses: tailscale/",
        ):
            self.assertNotIn(privileged, waiting)
            self.assertIn(privileged, deployment)
        self.assertIn("needs: wait-for-ci", deployment)
        self.assertIn("superseded: ${{ steps.wait.outputs.superseded }}", waiting)
        self.assertIn("&& needs.wait-for-ci.outputs.superseded != 'true'", deployment.split("    steps:\n", 1)[0])
        # A failed wait must skip the job; only rollout readback/report steps run after failure.
        self.assertNotIn("always()", deployment.split("    steps:\n", 1)[0])
        self.assertIn(
            "- name: Require standing rollout authority\n        if: env.ROLLOUT == 'true'\n",
            waiting,
        )
        self.assertIn("ROLLOUT: ${{ inputs.operation == 'rollout' || inputs.operation == 'rollout-fix' }}", workflow)
        self.assertIn('if [[ "$NUC_ROLLOUT" != continuous ]]; then', waiting)
        self.assertIn("NUC_ROLLOUT: ${{ vars.NUC_ROLLOUT }}", waiting)
        self.assertIn("mise run nuc revision \"$TARGET\" published", deployment)
        self.assertIn('mise run nuc revision "$DEPLOY_SHA"\n', deployment)
        self.assertIn("inputs.expected_sha", deployment)
        self.assertIn("mise run nuc revision", deployment)
        for name, condition in (
            ("Fetch, build, activate and verify on the NUC",
             "steps.revision.outputs.operation == 'deploy' || steps.revision.outputs.operation == 'repair-service'"),
            ("Record deployed revision", "steps.revision.outputs.operation == 'deploy'"),
        ):
            self.assertIn(
                f"- name: {name}\n        if: {condition}\n",
                deployment,
            )
        self.assertIn("NUC_REPAIR_TRANSACTION: ${{ inputs.operation == 'repair-service' && 'true' || 'false' }}", deployment)
        for name in (
            "Check live orb pilot capacity before activation",
            "Verify live orb pilot backend",
        ):
            self.assertIn(
                f"- name: {name}\n"
                "        if: steps.revision.outputs.operation == 'deploy' && inputs.orb_pilot\n",
                deployment,
            )
        self.assertIn(
            "- name: Restart Bluetooth once and allow automatic HA retry\n"
            "        if: inputs.operation == 'ha-diagnostics' && inputs.restart_bluetooth\n",
            deployment,
        )
        self.assertIn("default: false", triggers.split("restart_bluetooth:", 1)[1])
        self.assertIn("default: false", triggers.split("ha_monitor:", 1)[1])
        for name in (
            "Configure approved HA monitor before activation",
            "Allow two automatic HA monitor runs",
        ):
            self.assertIn(
                f"- name: {name}\n"
                "        if: steps.revision.outputs.operation == 'deploy' && inputs.ha_monitor\n",
                deployment,
            )
        self.assertIn(
            "- name: Release inherited pilot locks before activation\n"
            "        if: steps.revision.outputs.operation == 'deploy' && inputs.recover_orb_pilot\n",
            deployment,
        )

    def test_source_recovery_refreshes_stale_credentials_without_exposing_them(self):
        workflow = (ROOT / ".github/workflows/deploy-nuc.yml").read_text()
        step = workflow.split(
            "      - name: Probe and refresh existing Nix source access without activation\n", 1
        )[1].split("      - name:", 1)[0]
        self.assertIn("if: inputs.operation == 'nix-source-recovery'", step)
        source = textwrap.dedent(step.split("<<'PY'\n", 1)[1].rsplit("          PY", 1)[0])
        for case, succeeds, refreshes in (
            ("valid", True, False),
            ("stale", True, True),
            ("invalid", False, True),
            ("scope", False, True),
            ("network", False, False),
            ("refresh-failure", False, True),
            ("fetch-failure", False, False),
            ("ha-changed", False, False),
        ):
            with self.subTest(case=case):
                state = {"refreshed": False, "fetched": False}
                output = io.StringIO()

                def readback(command, **kwargs):
                    if command[0] == "nixos-version":
                        return "unchanged-revision\n"
                    pid = 99 if case == "ha-changed" and state["fetched"] else 42
                    return f"ActiveState=active\nMainPID={pid}\nExecMainStartTimestampMonotonic=123\n"

                def run(command, **kwargs):
                    if command == ["systemctl", "restart", "opnix-secrets.service"]:
                        state["refreshed"] = True
                        return subprocess.CompletedProcess(command, int(case == "refresh-failure"))
                    self.assertEqual(command, ["nix-private-github", "nix", "flake", "prefetch",
                        "github:edmundmiller/family-ops/" + SHA, "--json"])
                    state["fetched"] = True
                    return subprocess.CompletedProcess(command, int(case == "fetch-failure"))

                def request(request, **kwargs):
                    token = request.get_header("Authorization")
                    if case == "network":
                        raise TimeoutError("sensitive-error-body")
                    status = 200
                    if case == "invalid" or (case == "stale" and token.endswith("old-secret")):
                        status = 401
                    if case in ("scope", "refresh-failure") and "/commits/" in request.full_url:
                        status = 404
                    if status != 200:
                        raise HTTPError(request.full_url, status, "sensitive-error-body", {}, None)
                    response = MagicMock()
                    response.__enter__.return_value.status = status
                    return response

                with (
                    patch("socket.gethostname", return_value="nuc"),
                    patch.object(sys, "argv", ["-", SHA]),
                    patch.object(Path, "read_text", side_effect=lambda: "new-secret" if state["refreshed"] else "old-secret"),
                    patch("subprocess.check_output", side_effect=readback),
                    patch("subprocess.run", side_effect=run),
                    patch("urllib.request.urlopen", side_effect=request),
                    patch("sys.stdout", output),
                    patch("sys.stderr", output),
                ):
                    if succeeds:
                        exec(compile(source, "<source-recovery>", "exec"), {})
                    else:
                        with self.assertRaises(AssertionError):
                            exec(compile(source, "<source-recovery>", "exec"), {})
                self.assertEqual(state["refreshed"], refreshes)
                self.assertEqual(state["fetched"], case in ("valid", "stale", "fetch-failure", "ha-changed"))
                self.assertIn("configurationAndHaUnchanged=" + str(case != "ha-changed").lower(), output.getvalue())
                for secret in ("old-secret", "new-secret", "sensitive-error-body"):
                    self.assertNotIn(secret, output.getvalue())

    def test_bluetooth_recovery_checks_host_and_preserves_ha_process(self):
        setup = r"""
            sleep() { :; }
            tailscale() { bash -c "$3"; }
            hostname() { printf '%s\n' "$TARGET_HOST"; }
            nixos-version() { printf 'unchanged-revision\n'; }
            systemctl() {
              case "$*" in
                'show home-assistant.service -p MainPID --value')
                  cat "$GITHUB_FIXTURE/ha-pid" ;;
                'show bluetooth.service -p MainPID -p ActiveEnterTimestamp')
                  printf 'MainPID=%s\n' "$(cat "$GITHUB_FIXTURE/bluetooth-pid")" ;;
                'is-active --quiet home-assistant.service'|'is-active --quiet bluetooth.service')
                  return 0 ;;
                *) return 77 ;;
              esac
            }
            sudo() {
              test "$*" = '-n systemctl restart bluetooth.service' || return 78
              pid=$(cat "$GITHUB_FIXTURE/bluetooth-pid")
              printf '%s\n' "$((pid + 1))" > "$GITHUB_FIXTURE/bluetooth-pid"
              if test "$CHANGE_HA_PID" = true; then
                printf '201\n' > "$GITHUB_FIXTURE/ha-pid"
              fi
            }
            export -f hostname nixos-version systemctl sudo
        """
        for host, change_ha, accepted in (
            ("nuc", "false", True),
            ("another-host", "false", False),
            ("nuc", "true", False),
        ):
            with self.subTest(host=host, change_ha=change_ha):
                (self.root / "bluetooth-pid").write_text("100\n")
                (self.root / "ha-pid").write_text("200\n")
                result = self.workflow_shell(
                    "Restart Bluetooth once and allow automatic HA retry",
                    setup=textwrap.dedent(setup)
                    + f'export TARGET_HOST="{host}" CHANGE_HA_PID="{change_ha}"\n',
                )
                self.assertEqual(result.returncode == 0, accepted, result.stderr)
                self.assertEqual(
                    (self.root / "bluetooth-pid").read_text(),
                    "101\n" if host == "nuc" else "100\n",
                )
                if change_ha == "false":
                    self.assertEqual((self.root / "ha-pid").read_text(), "200\n")

    def test_homekit_retry_preserves_ha_start_and_rejects_unsafe_targets(self):
        setup = r"""
            tailscale() { bash -c "$3"; }
            hostname() { printf '%s\n' "$TARGET_HOST"; }
            systemctl() {
              case "$*" in
                'is-active --quiet home-assistant.service') return 0 ;;
                'show home-assistant.service -p MainPID -p ExecMainStartTimestampMonotonic')
                  cat "$GITHUB_FIXTURE/ha-start" ;;
                *) return 77 ;;
              esac
            }
            sudo() {
              test "$*" = '-n uv run --no-project --script - homekit-entry --url http://127.0.0.1:8123 --token-file /run/agenix/ha-service-token --timeout 30 --entry-id target --reload --json' || return 78
              cat > /dev/null
              touch "$GITHUB_FIXTURE/retried"
              if test "$CHANGE_HA_START" = true; then
                printf 'MainPID=200\nExecMainStartTimestampMonotonic=999\n' > "$GITHUB_FIXTURE/ha-start"
              fi
              printf '{"status":"healthy"}\n'
            }
            export -f hostname systemctl sudo
        """
        for host, identifier, changed, accepted in (
            ("nuc", "target", "false", True),
            ("nuc", "target", "true", False),
            ("another-host", "target", "false", False),
            ("nuc", "target;false", "false", False),
        ):
            with self.subTest(host=host, identifier=identifier, changed=changed):
                (self.root / "retried").unlink(missing_ok=True)
                (self.root / "ha-start").write_text("MainPID=200\nExecMainStartTimestampMonotonic=123\n")
                result = self.workflow_shell(
                    "Retry exactly one approved failing HomeKit entry without restarting HA",
                    setup=textwrap.dedent(setup) + f'export TARGET_HOST="{host}" ENTRY_ID="{identifier}" CHANGE_HA_START="{changed}"\n',
                )
                self.assertEqual(result.returncode == 0, accepted, result.stderr)
                self.assertEqual((self.root / "retried").exists(), host == "nuc" and identifier == "target")

    def test_homebridge_recovery_requires_missing_listener_and_preserves_ha(self):
        setup = r"""
            tailscale() { bash -c "$3"; }
            hostname() { printf '%s\n' "$TARGET_HOST"; }
            sleep() { :; }
            ss() {
              test "$*" = '-H -ltn sport = :51826' || return 77
              if test "$LISTENER_READ_FAILED" = true; then return 79; fi
              if test -f "$GITHUB_FIXTURE/hap-listening"; then printf 'LISTEN\n'; fi
            }
            systemctl() {
              case "$*" in
                'is-active --quiet home-assistant.service'|'is-active --quiet homebridge.service') return 0 ;;
                'show home-assistant.service -p MainPID -p ExecMainStartTimestampMonotonic') cat "$GITHUB_FIXTURE/ha-start" ;;
                *) return 77 ;;
              esac
            }
            sudo() {
              test "$*" = '-n systemctl restart homebridge.service' || return 78
              printf 'restart\n' >> "$GITHUB_FIXTURE/homebridge-restarts"
              if test "$RECOVER_HAP" = true; then touch "$GITHUB_FIXTURE/hap-listening"; fi
              if test "$CHANGE_HA_START" = true; then
                printf 'MainPID=200\nExecMainStartTimestampMonotonic=999\n' > "$GITHUB_FIXTURE/ha-start"
              fi
              return 0
            }
            export -f hostname sleep ss systemctl sudo
        """
        for host, already_listening, recover, changed, read_failed, accepted in (
            ("nuc", False, "true", "false", "false", True),
            ("nuc", True, "true", "false", "false", False),
            ("another-host", False, "true", "false", "false", False),
            ("nuc", False, "false", "false", "false", False),
            ("nuc", False, "true", "true", "false", False),
            ("nuc", False, "true", "false", "true", False),
        ):
            with self.subTest(host=host, listening=already_listening, recover=recover, changed=changed):
                listener = self.root / "hap-listening"
                listener.unlink(missing_ok=True)
                if already_listening:
                    listener.touch()
                restarts = self.root / "homebridge-restarts"
                restarts.unlink(missing_ok=True)
                (self.root / "ha-start").write_text("MainPID=200\nExecMainStartTimestampMonotonic=123\n")
                result = self.workflow_shell(
                    "Restart only Homebridge when its configured HAP listener is missing",
                    setup=textwrap.dedent(setup) + f'export TARGET_HOST="{host}" RECOVER_HAP="{recover}" CHANGE_HA_START="{changed}" LISTENER_READ_FAILED="{read_failed}"\n',
                )
                self.assertEqual(result.returncode == 0, accepted, result.stderr)
                expected = "restart\n" if host == "nuc" and not already_listening and read_failed == "false" else ""
                self.assertEqual(restarts.read_text() if restarts.exists() else "", expected)

    def test_diagnostics_preserve_unhealthy_and_unknown_results_without_activation(self):
        workflow = (ROOT / ".github/workflows/deploy-nuc.yml").read_text()
        self.assertIn(
            "- name: Inspect running HA without activation\n"
            "        if: (success() || (failure() && (steps.critical_history.outcome == 'failure' || steps.homekit_retry.outcome == 'failure' || steps.homebridge_recovery.outcome == 'failure'))) && (inputs.operation == 'ha-diagnostics' || inputs.operation == 'ha-homekit-retry' || inputs.operation == 'ha-homebridge-recovery')\n",
            workflow,
        )
        for code, status, pura_args in ((0, "healthy", ""), (1, "unhealthy", "--pura-area living_room"), (2, "unknown", "")):
            with self.subTest(status=status):
                self.env["PURA_TARGET_ARGS"] = pura_args
                report = {
                    "schema_version": 1,
                    "status": status,
                    "checks": {"repairs": {"issues": [{"issue_id": "backup_repair"}]}},
                }
                setup = (
                    f'export RUNNER_TEMP="{self.root}"\n'
                    f'export GITHUB_STEP_SUMMARY="{self.root / "summary"}"\n'
                    "tailscale() { printf '%s' \"${@: -1}\" > \"$RUNNER_TEMP/remote-command\"; cat > /dev/null; "
                    f"printf '%s\\n' '{json.dumps(report)}'; return {code}; }}\n"
                )
                result = self.workflow_shell(
                    "Inspect running HA without activation", setup=setup
                )
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertEqual(json.loads(result.stdout), report)
                self.assertIn("backup_repair", (self.root / "summary").read_text())
                command = (self.root / "remote-command").read_text()
                self.assertEqual(
                    re.findall(r"--expected-warning\s+(\S+)", command),
                    ["backup/automatic_backup_failed@2026-04-17T04:28:36.370422+00:00"],
                )
                household = (ROOT / "hosts/nuc-home/household.nix").read_text()
                self.assertEqual(
                    re.findall(r"--expected-offline\s+(\S+)", command),
                    ["brother", *re.findall(r'"((?:roomba|xiaomi_miio)/[A-Z0-9]+)"', household)],
                )
                self.assertEqual("--pura-area living_room" in command, bool(pura_args))

    def test_read_only_diagnostics_follow_materialized_token_rename(self):
        sudo = self.root / "sudo"
        sudo.write_text(f"#!{sys.executable}\n" + textwrap.dedent('''
            import json, os, sys
            args = sys.argv[1:]
            if args[1] == "test":
                assert args == ["-n", "test", "-e", "/run/agenix/ha-service-token"]
                sys.exit(0 if os.environ["NEW_TOKEN_EXISTS"] == "true" else 1)
            assert args[:2] == ["-n", "uv"]
            assert args[args.index("--token-file") + 1] == os.environ["EXPECTED_TOKEN_FILE"]
            sys.stdin.read()
            print(json.dumps({"schema_version": 1, "status": os.environ["READER_STATUS"]}))
            sys.exit(int(os.environ["READER_CODE"]))
        '''))
        sudo.chmod(0o755)
        setup = r'''
            tailscale() { bash -c "$3"; }
            hostname() { echo nuc; }
            nixos-version() { echo active-revision; }
            systemctl() { :; }
            export -f hostname nixos-version systemctl
        '''
        for step in (
            "Inventory Marketplace without activation or catalog changes",
            "Inspect running HA without activation",
        ):
            for new_exists, expected_file, code, status in (
                (True, "ha-service-token", 0, "healthy"),
                (False, "ha-hermes-token", 0, "healthy"),
                (True, "ha-service-token", 2, "unknown"),
                (False, "ha-hermes-token", 2, "unknown"),
            ):
                with self.subTest(step=step, new_exists=new_exists, code=code):
                    self.env.update(
                        NEW_TOKEN_EXISTS=str(new_exists).lower(),
                        EXPECTED_TOKEN_FILE=f"/run/agenix/{expected_file}",
                        READER_CODE=str(code), READER_STATUS=status,
                        RUNNER_TEMP=str(self.root),
                        GITHUB_STEP_SUMMARY=str(self.root / "summary"),
                        PURA_TARGET_ARGS="",
                    )
                    result = self.workflow_shell(step, setup=textwrap.dedent(setup))
                    self.assertEqual(result.returncode, code, result.stderr)
                    self.assertEqual(json.loads(result.stdout)["status"], status)
                    self.assertIn(
                        f"ha_diagnostic_token_file=/run/agenix/{expected_file}",
                        result.stderr,
                    )

    def test_monitor_observation_requires_one_aggregate_report(self):
        report = {
            "backend": "gatus", "observed_at": "2026-11-19T22:52:33Z",
            "probes": [{"timestamp": "2026-11-19T22:52:00Z", "success": False}] * 1500,
            "probe_coverage": {"complete": False}, "journal": {"last_status": "unhealthy"},
            "local_status": {"status": "unhealthy"},
            "timer_active": True, "status_server_active": True,
        }
        sudo = self.root / "sudo"
        sudo.write_text(
            f"#!{sys.executable}\n"
            "import os, sys\n"
            "source = sys.stdin.read()\n"
            "if source:\n"
            "    assert 'def inspect(args):' in source\n"
            "    assert sys.argv[1:] == ['-n', 'uv', 'run', '--no-project', 'python', '-', 'status', '--since-hours', '24']\n"
            "    print(os.environ['MONITOR_OUTPUT'], end='')\n"
            "sys.exit(int(os.environ['READ_CODE']))\n"
        )
        sudo.chmod(0o755)
        setup = r"""
            tailscale() { bash -c "$3"; }
            hostname() { printf 'nuc\n'; }
            nixos-version() { printf 'unchanged-revision\n'; }
            systemctl() { printf 'Result=success\n'; }
            export -f hostname nixos-version systemctl
        """
        self.assertGreater(len(json.dumps(report)), 65536)
        self.env.update(RUNNER_TEMP=str(self.root), REQUIRE_LIVE="")
        for output, code, accepted in (
            (json.dumps(report), 0, True),
            ("", 0, False),
            ("{}", 0, False),
            (json.dumps(report | {"probes": []}) * 2, 0, False),
            (json.dumps(report), 2, False),
        ):
            with self.subTest(output=output, code=code):
                self.env.update(MONITOR_OUTPUT=output, READ_CODE=str(code))
                result = self.workflow_shell(
                    "Inspect Gatus history and privacy-filtered HA runtime aggregates",
                    setup=textwrap.dedent(setup),
                )
                self.assertEqual(result.returncode == 0, accepted, result.stderr)
                if accepted:
                    self.assertEqual(json.loads(result.stdout), report)
                    self.assertLess(max(map(len, result.stdout.splitlines())), 65536)
                    self.assertIn("unchanged-revision", result.stderr)

    def test_climate_diagnostics_is_isolated_and_preserves_read_failures(self):
        name = "Inspect climate mapping and categorized retained errors without activation"
        workflow = (ROOT / ".github/workflows/deploy-nuc.yml").read_text()
        self.assertIn(f"- name: {name}\n        if: inputs.operation == 'ha-climate-diagnostics'\n", workflow)
        self.assertIn("          - ha-climate-diagnostics\n", workflow)
        sudo = self.root / "sudo"
        sudo.write_text(
            f"#!{sys.executable}\n"
            "import os, sys\n"
            "assert sys.argv[1:] == ['-n', 'uv', 'run', '--no-project', '--script', '-']\n"
            "sys.stdin.read()\n"
            "print('{\"mapping\":{\"entity_id\":\"climate.master_suite\"}}')\n"
            "sys.exit(int(os.environ['READ_CODE']))\n"
        )
        sudo.chmod(0o755)
        setup = r"""
            tailscale() { bash -c "$3"; }
            hostname() { printf '%s\n' "$TARGET_HOST"; }
            nixos-version() { printf 'unchanged-revision\n'; }
            export -f hostname nixos-version
        """
        for host, code in (("nuc", 0), ("nuc", 2), ("another-host", 0)):
            with self.subTest(host=host, code=code):
                result = self.workflow_shell(name, setup=textwrap.dedent(setup) + f'export TARGET_HOST="{host}" READ_CODE={code}\n')
                self.assertEqual(result.returncode, code if host == "nuc" else 1, result.stderr)
                if host == "nuc":
                    self.assertEqual(json.loads(result.stdout)["mapping"]["entity_id"], "climate.master_suite")
                    self.assertIn("unchanged-revision", result.stderr)
                else:
                    self.assertEqual(result.stdout, "")

    def test_ha_baseline_key_is_bound_to_the_protected_peer_and_direction(self):
        whois = self.root / "tailscale"
        whois.write_text('#!/bin/sh\nprintf "%s\\n" "$PEER"\n')
        whois.chmod(0o755)
        peer = "100.65.1.2"
        key = "A" * 68

        def authorize(operation="release", tag="github-nuc-deploy", address=peer):
            node = {"Name": f"ha-home-{operation}-123.cinnamon-rooster.ts.net.",
                    "Tags": [f"tag:{tag}"], "Addresses": [f"{peer}/32"]}
            return subprocess.check_output(
                ["bash", ROOT / "hosts/nuc-home/ha-actions-key.sh", "emiller", "ssh-ed25519", key,
                 f"100.91.49.46 22 {address} 4567"], text=True,
                env=self.env | {"PEER": json.dumps({"Node": node}), "command": "/fixture"},
            ).strip()

        for operation in ("custody", "release", "rollback"):
            self.assertEqual(authorize(operation), f'from="{peer}",restrict,command="/fixture {operation}" ssh-ed25519 {key}')
        for operation in ("system", "revert"):
            self.assertEqual(authorize(operation), f'from="{peer}",restrict,command="/fixture {operation} 123" ssh-ed25519 {key}')
        self.assertEqual(authorize(tag="server"), "")
        self.assertEqual(authorize(operation="other"), "")
        self.assertEqual(authorize(address="100.65.1.3"), "")
        self.assertEqual(authorize(address="192.168.1.222"), "")

    def test_recurrence_workflow_transports_only_bounded_read_arguments(self):
        name = "Inspect one bounded climate recurrence without activation"
        workflow = (ROOT / ".github/workflows/deploy-nuc.yml").read_text()
        self.assertIn(f"- name: {name}\n        if: inputs.operation == 'ha-climate-recurrence'\n", workflow)
        self.assertIn("ping: ${{ inputs.operation != 'ha-climate-recurrence' &&", workflow)
        sudo = self.root / "sudo"
        sudo.write_text(
            f"#!{sys.executable}\n"
            "import os, sys\n"
            "assert sys.argv[1:] == ['-n', 'uv', 'run', '--no-project', '--script', '-', "
            "'--incident-start', os.environ['INCIDENT_START'], '--incident-cutoff', os.environ['INCIDENT_CUTOFF'], "
            "'--recovered-at', os.environ['RECOVERED_AT'], '--entity', os.environ['CLIMATE_ENTITY']]\n"
            "sys.stdin.read()\n"
            "print('{\"snapshot\":1}')\n"
            "sys.exit(int(os.environ['READ_CODE']))\n"
        )
        sudo.chmod(0o755)
        setup = r"""
            tailscale() { bash -c "$3"; }
            hostname() { printf '%s\n' "$TARGET_HOST"; }
            nixos-version() { printf 'unchanged-revision\n'; }
            export -f hostname nixos-version
        """
        self.env.update(INCIDENT_START="2026-11-01T06:59:00.123456Z", INCIDENT_CUTOFF="2026-11-01T07:12:00+00:00", RECOVERED_AT="", CLIMATE_ENTITY="climate.main_floor")
        for host, code in (("nuc", 0), ("nuc", 2), ("another-host", 0)):
            with self.subTest(host=host, code=code):
                result = self.workflow_shell(name, setup=textwrap.dedent(setup) + f'export TARGET_HOST="{host}" READ_CODE={code}\n')
                self.assertEqual(result.returncode, code if host == "nuc" else 1, result.stderr)
                self.assertEqual(result.stdout, '{"snapshot":1}\n' if host == "nuc" else "")
        for start, cutoff, recovered in (("", "2026-11-01T07:12:00Z", ""),
                                         ("2026-11-01T06:59:00Z", "2026-11-01T07:12:00Z", "'; exit 0 #")):
            self.env.update(INCIDENT_START=start, INCIDENT_CUTOFF=cutoff, RECOVERED_AT=recovered)
            result = self.workflow_shell(name, setup="tailscale() { echo unexpected-host-read; };\n")
            self.assertEqual((result.returncode, result.stdout), (2, ""))


class CriticalEntityHistoryTests(unittest.TestCase):
    def invoke(self, lines=(), error=None, now="2026-11-11T02:51:59+00:00"):
        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime.fromisoformat(now).astimezone(tz)

        output = io.StringIO()
        journal = subprocess.CompletedProcess(
            [], 0, "private journal text\n" + "\n".join(map(json.dumps, lines))
        )
        with patch("subprocess.run", return_value=journal, side_effect=error), patch("sys.stdout", output), patch("datetime.datetime", Clock):
            with self.assertRaises(SystemExit) as exit_status:
                runpy.run_path(str(ROOT / "modules/services/hass/critical-entity-history.py"), run_name="__main__")
        self.assertNotIn("private", output.getvalue())
        return exit_status.exception.code, json.loads(output.getvalue())

    def test_only_bounded_allowlisted_entity_failures_leave_the_host(self):
        def report(at, status, failures=()):
            return {
                "schema_version": 1, "observed_at": at,
                "checks": {
                    "critical_entities": {"status": status, "failures": list(failures)},
                    "repairs": {"details": "private repair"},
                },
            }

        code, result = self.invoke([
            report("2026-11-10T02:51:58Z", "unhealthy", [{"entity_id": "climate.main_floor", "state": "missing"}]),
            report("2026-11-10T16:59:00Z", "healthy"),
            report("2026-11-10T06:21:00Z", "unhealthy", [
                {"entity_id": "climate.master_suite", "state": "unavailable", "attributes": "private attributes"},
                {"entity_id": "private.person", "state": "unavailable"},
                {"entity_id": "script.goodnight", "state": "private state"},
            ]),
            report("2026-11-10T02:51:59Z", "unhealthy", [{"entity_id": "script.good_morning", "state": "unknown"}]),
            report("2026-11-11T02:52:00Z", "unhealthy"),
        ])
        self.assertEqual(code, 0)
        self.assertEqual(result["retained_reports"], 3)
        self.assertEqual(result["last_report"], {"observed_at": "2026-11-10T16:59:00+00:00", "status": "healthy"})
        self.assertEqual(result["omitted_unrecognized_failures"], 2)
        self.assertEqual(result["nonhealthy_critical_reports"], [
            {"observed_at": "2026-11-10T02:51:59+00:00", "status": "unhealthy", "failures": [{"entity_id": "script.good_morning", "state": "unknown"}]},
            {"observed_at": "2026-11-10T06:21:00+00:00", "status": "unhealthy", "failures": [{"entity_id": "climate.master_suite", "state": "unavailable"}]},
        ])

    def test_history_tracks_current_day_instead_of_a_fixed_assessment(self):
        def report(at):
            return {"schema_version": 1, "observed_at": at,
                    "checks": {"critical_entities": {"status": "healthy"}}}

        code, result = self.invoke([
            report("2026-11-10T16:59:00Z"),
            report("2026-11-23T23:15:59Z"),
            report("2026-11-23T23:16:00Z"),
            report("2026-11-24T23:16:00Z"),
            report("2026-11-24T23:16:01Z"),
        ], now="2026-11-24T23:16:00+00:00")
        self.assertEqual(code, 0)
        self.assertEqual(result["window_start"], "2026-11-23T23:16:00+00:00")
        self.assertEqual(result["window_end"], "2026-11-24T23:16:00+00:00")
        self.assertEqual(result["retained_reports"], 2)

    def test_empty_or_unreadable_history_is_not_reported_as_healthy(self):
        self.assertEqual(self.invoke()[0], 2)
        code, result = self.invoke(error=subprocess.CalledProcessError(1, ["journalctl"], stderr="private error"))
        self.assertEqual((code, result), (2, {"status": "unknown", "error_type": "CalledProcessError"}))


class PlantEntityDiagnosticsTests(unittest.TestCase):
    def invoke(self, missing_anchor=False, denied=False, same_device=False):
        socket = MagicMock()
        socket.__enter__.return_value = socket
        top_device = "private-bottom-device" if same_device else "private-top-device"
        entities = [
            {"entity_id": "button.living_room_top_plant_light_identify", "device_id": top_device},
            {"entity_id": "switch.outlet_42", "device_id": top_device, "original_name": "Outlet"},
            {"entity_id": "light.disabled_control", "device_id": top_device, "disabled_by": "user"},
            {"entity_id": "switch.plant_glow_light", "device_id": "private-bottom-device"},
            {"entity_id": "switch.living_room_top_plant_light", "device_id": "private-decoy-device"},
            {"entity_id": "sensor.top_power", "device_id": top_device},
        ]
        if missing_anchor:
            entities.pop(0)
        results = {
            "config/entity_registry/list": entities,
            "config/device_registry/list": [
                {"id": top_device, "name": "Plant device", "identifiers": ["private-serial"]},
                {"id": "private-bottom-device", "name_by_user": "Bottom device"},
            ],
            "get_states": [
                {"entity_id": "switch.outlet_42", "state": "on", "attributes": {
                    "friendly_name": "Top outlet", "private": "private-attribute"}},
                {"entity_id": "switch.plant_glow_light", "state": "off"},
                {"entity_id": "switch.living_room_top_plant_light", "state": "on"},
            ],
        }
        replies = [json.dumps({"type": "auth_required"})]

        def receive_command(raw):
            message = json.loads(raw)
            if message["type"] == "auth":
                replies.append(json.dumps({"type": "auth_ok"}))
            else:
                if message["type"] not in results:
                    raise PermissionError("Fixture rejects writes or unrelated reads")
                replies.append(json.dumps({
                    "id": message["id"], "type": "result", "success": not denied,
                    "result": results[message["type"]], "error": {"message": "private-error"},
                }))

        socket.send.side_effect = receive_command
        socket.recv.side_effect = lambda **_kwargs: replies.pop(0)
        client = MagicMock()
        client.connect.return_value = socket
        modules = {name: MagicMock() for name in ("websockets", "websockets.sync")}
        modules["websockets.sync.client"] = client
        output = io.StringIO()
        with patch.dict(sys.modules, modules), patch.object(Path, "read_text", return_value="private-token"), patch("sys.stdout", output):
            with self.assertRaises(SystemExit) as exit_status:
                runpy.run_path(str(ROOT / "modules/services/hass/plant-entity-diagnostics.py"), run_name="__main__")
        self.assertNotIn("private", output.getvalue())
        return exit_status.exception.code, json.loads(output.getvalue())

    def test_registry_membership_not_name_determines_power_controls(self):
        code, result = self.invoke()
        self.assertEqual(code, 0)
        self.assertIs(result["same_device"], False)
        top = result["plants"]["top_two_levels"]
        self.assertEqual([control["entity_id"] for control in top["controls"]], [
            "light.disabled_control", "switch.outlet_42",
        ])
        self.assertEqual(top["controls"][0]["disabled_by"], "user")
        self.assertEqual(top["controls"][0]["state"], "missing")
        self.assertEqual(top["controls"][1]["state"], "on")
        bottom = result["plants"]["bottom_level"]
        self.assertEqual(bottom["device_name"], "Bottom device")
        self.assertEqual(bottom["controls"][0]["entity_id"], "switch.plant_glow_light")
        self.assertEqual(bottom["controls"][0]["state"], "off")
        self.assertIs(self.invoke(same_device=True)[1]["same_device"], True)

    def test_missing_or_denied_registry_does_not_guess_an_entity(self):
        for options in ({"missing_anchor": True}, {"denied": True}):
            with self.subTest(options=options):
                code, result = self.invoke(**options)
                self.assertEqual(code, 2)
                self.assertEqual(result["status"], "unknown")
                self.assertNotIn("plants", result)


class ClimateEntityDiagnosticsTests(unittest.TestCase):
    def invoke(self, lines=(), error=None, denied=False, args=(), state_error=None, state=None,
               diagnostics=None, diagnostics_error=None, device_id="d" * 32,
               entity="climate.master_suite"):
        socket = MagicMock()
        socket.__enter__.return_value = socket

        def receive_command(raw):
            message = json.loads(raw)
            if message["type"] not in ("auth", "config/entity_registry/get", "config_entries/get"):
                raise PermissionError("Fixture rejects non-read commands")
            if message["type"] == "config/entity_registry/get" and message.get("entity_id") != entity:
                raise PermissionError("Fixture rejects unrelated entities")

        socket.send.side_effect = receive_command
        socket.recv.side_effect = list(map(json.dumps, [
            {"type": "auth_required"}, {"type": "auth_ok"},
            {"id": 1, "type": "result", "success": not denied, "result": {
                "entity_id": entity, "platform": "homekit_controller",
                "config_entry_id": "a" * 32, "disabled_by": None,
                "device_id": device_id, "unique_id": "private-device", "name": "private-title",
            }, "error": {"message": "private-error"}},
            {"id": 2, "type": "result", "success": True, "result": [
                {"entry_id": "b" * 32, "domain": "ecobee", "state": "setup_error"},
                {"entry_id": "a" * 32, "domain": "homekit_controller", "state": "loaded", "title": "private-title", "data": {"password": "private-password"}},
            ]},
        ]))
        client = MagicMock()
        client.connect.return_value = socket
        modules = {name: MagicMock() for name in ("websockets", "websockets.sync")}
        modules["websockets.sync.client"] = client
        def read_journal(command, **_kwargs):
            if error:
                raise error
            # journalctl JSON replaces oversized fields with null unless --all is set.
            records = [
                record | {"MESSAGE": None}
                if "--all" not in command and isinstance(record.get("MESSAGE"), str)
                and len(record["MESSAGE"].encode()) > 4096 else record
                for record in lines
            ]
            return subprocess.CompletedProcess(command, 0, "\n".join(map(json.dumps, records)))

        state = state if state is not None else {
            "entity_id": entity, "state": "heat",
            "last_changed": "2026-11-01T07:02:00Z", "last_updated": "2026-11-01T07:03:00Z",
            "attributes": {"private": "192.0.2.42"}, "context": {"user_id": "private"},
        }

        diagnostic = diagnostics if diagnostics is not None else {
            "home_assistant": {"version": "2026.11.0", "private": "private"},
            "data": {
                "config-entry": {"title": "private", "data": {"Connection": "IP", "iOSDeviceLTSK": "private"}},
                "device": {"manfacturer": "ecobee", "model": "EB-STATE5-01",
                           "sw_version": "4.9.30.7", "hw_version": "1.0", "name": "private",
                           "entities": [{"state": "private"}]},
                "entity-map": [{"private": "192.0.2.42"}],
            },
        }

        def state_response(request, **_kwargs):
            if request.get_method() != "GET":
                raise PermissionError("Fixture rejects writes")
            if request.full_url == "http://127.0.0.1:8123/api/states/" + entity:
                if state_error:
                    raise state_error
                body = state
            elif request.full_url == f"http://127.0.0.1:8123/api/diagnostics/config_entry/{'a' * 32}/device/{'d' * 32}":
                if diagnostics_error:
                    raise diagnostics_error
                body = diagnostic
            else:
                raise PermissionError("Fixture rejects unrelated reads")
            response = MagicMock()
            response.__enter__.return_value = io.StringIO(json.dumps(body))
            return response

        output = io.StringIO()
        read_text = Path.read_text
        def read_file(path, *positional, **keywords):
            if str(path) == "/run/agenix/ha-service-token":
                return "private-token"
            return read_text(path, *positional, **keywords)

        with patch.dict(sys.modules, modules), patch.object(Path, "read_text", read_file), patch("subprocess.run", side_effect=read_journal), patch("urllib.request.urlopen", side_effect=state_response), patch.object(sys, "argv", ["reader", *args]), patch("sys.stdout", output):
            with self.assertRaises(SystemExit) as exit_status:
                runpy.run_path(str(ROOT / "modules/services/hass/climate-entity-diagnostics.py"), run_name="__main__")
        self.assertNotIn("private", output.getvalue())
        self.assertNotIn("192.0.2.42", output.getvalue())
        return exit_status.exception.code, json.loads(output.getvalue()) if output.getvalue() else None

    def record(self, at, message):
        return {"__REALTIME_TIMESTAMP": str(round(datetime.fromisoformat(at).timestamp() * 1_000_000)), "MESSAGE": message}

    def test_main_floor_read_uses_its_own_mapping_without_changing_automatic_capture(self):
        code, result = self.invoke(
            lines=[self.record("2026-11-01T07:00:00+00:00", "unrelated")],
            entity="climate.main_floor",
            args=["--entity", "climate.main_floor", "--incident-start", "2026-11-01T07:00:00Z",
                  "--incident-cutoff", "2026-11-01T07:01:00Z"],
        )
        self.assertEqual(code, 0)
        self.assertEqual(result["mapping"]["entity_id"], "climate.main_floor")
        self.assertEqual(result["current_state"]["entity_id"], "climate.main_floor")
        self.assertEqual(result["mapping"]["integration_domain"], "homekit_controller")
        code, result = self.invoke(args=["--entity", "climate.main_floor", "--automatic-request", "unused", "--state-directory", "unused"])
        self.assertEqual((code, result["status"]), (2, "unknown"))

    def test_automatic_capture_bounds_incidents_preserves_recovery_and_rejects_stale_requests(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            request_path = root / "request.json"
            args = ["--automatic-request", str(request_path), "--state-directory", str(root)]
            for state, expected in [
                ("available", None), ("unavailable", "unavailable"),
                ("unavailable", "unavailable"), ("unknown", None),
                ("unavailable", "unavailable"), ("unavailable", None),
                ("available", "recovery"), ("available", None), ("unavailable", "unavailable"),
            ]:
                request_path.write_text(json.dumps({"observed_at": datetime.now(UTC).isoformat(), "state": state}))
                code, result = self.invoke(args=args)
                self.assertEqual(code, 0)
                if expected is None:
                    self.assertIsNone(result)
                else:
                    self.assertEqual(result["phase"], expected)
                    self.assertEqual(result["status"], "partial")
                    self.assertEqual(result["mapping"]["device"]["availability"]["status"], "unknown")
                    self.assertEqual(result["mapping"]["network_sources"]["controller_integrations"], [])
                    self.assertEqual((root / "latest.json").stat().st_mode & 0o777, 0o600)
                # The same request must not consume another attempt or repeat a GET.
                self.assertEqual(self.invoke(args=args), (0, None))
            self.assertEqual(json.loads((root / "incident.json").read_text())["attempts"], 1)
            for observed in (datetime.now(UTC) - timedelta(seconds=181), datetime.now(UTC) + timedelta(seconds=5)):
                request_path.write_text(json.dumps({"observed_at": observed.isoformat(), "state": "unavailable"}))
                self.assertEqual(self.invoke(args=args)[0], 2)
            request_path.write_text(json.dumps({"observed_at": datetime.now(UTC).isoformat(), "state": "unavailable"}))
            code, result = self.invoke(args=args, denied=True)
            self.assertEqual((code, result["status"]), (0, "unknown"))
            self.assertEqual(json.loads((root / "incident.json").read_text())["attempts"], 2)

    def test_cached_availability_does_not_conflate_characteristic_and_connection_failure(self):
        records = [self.record("2026-11-01T07:00:00+00:00", "unrelated")]
        args = ["--incident-start", "2026-11-01T07:00:00Z", "--incident-cutoff", "2026-11-01T07:01:00Z"]
        for connected, char_available, code in [(True, False, -70402), (False, True, 0), (False, True, -1)]:
            diagnostic = {
                "home_assistant": {"version": "2026.11.0"},
                "data": {
                    "device": {}, "config-entry": {"data": {"Connection": "IP"}},
                    "recurrence-availability": {
                        "entity_id": "climate.master_suite", "connection_available": connected,
                        "characteristics": [{"type": "current_temperature", "status_code": code,
                                             "available": char_available, "value": "private", "iid": "private"}],
                        "pairing_data": "private",
                    },
                },
            }
            result = self.invoke(records, args=args, diagnostics=diagnostic)[1]
            availability = result["mapping"]["device"]["availability"]
            self.assertEqual(availability["connection_available"], connected)
            self.assertEqual(availability["characteristics"], [{
                "type": "current_temperature", "status_code": code, "available": char_available,
            }])
            diagnostic["data"]["recurrence-availability"]["characteristics"][0]["status_code"] = "private"
            result = self.invoke(records, args=args, diagnostics=diagnostic)[1]
            self.assertEqual(result["mapping"]["device"]["availability"]["status"], "unknown")

    def test_runtime_mapping_and_bounded_error_categories_are_private(self):
        def record(at, message):
            if isinstance(message, str):
                level, body = message.split(" ", 1)
                logger = "" if body.startswith("[") else "[homeassistant.core] "
                message = f"2026-11-10 {at[:8]} {level} (MainThread) {logger}{body}"
                if at == "06:15:00":
                    message = "\x1b[33m" + message + "\x1b[0m"
                if at in {"06:15:00", "15:41:00"}:
                    message = list(message.encode("utf-8"))
            return self.record(f"2026-11-10T{at}+00:00", message)

        code, result = self.invoke([
            record("06:14:59.999999", "ERROR climate.master_suite timed out"),
            record("06:15:00", "WARNING [homeassistant.components.homekit_controller.connection] timed out private café 192.0.2.42"),
            record("06:38:00", "ERROR climate.master_suite connection reset private"),
            record("06:38:00.000001", "ERROR climate.master_suite timed out"),
            record("07:00:00", "ERROR climate.master_suite timed out"),
            record("08:49:00", "WARNING " + "a" * 32 + " Unauthorized 401 private"),
            record("08:50:00", "ERROR [homeassistant.components.homekit_controller_extra] timed out"),
            record("08:51:00", "ERROR climate.master_suite_backup timed out"),
            record("09:44:00", "ERROR [homeassistant.components.homekit_controller] 429 too many requests"),
            record("13:48:00", "ERROR [homeassistant.components.homekit_controller] private error"),
            record("15:40:00", "WARNING climate.master_suite unavailable and timed out"),
            record("15:41:00", "INFO [homeassistant.components.homekit_controller] Last ERROR for climate.master_suite: timeout; connection recovered"),
            record("15:42:00", [255]),
            record("15:43:00", [True, 2]),
            record("15:44:00", ["private", "messages"]),
        ])
        self.assertEqual(code, 0)
        self.assertEqual(result["mapping"], {
            "entity_id": "climate.master_suite", "platform": "homekit_controller",
            "config_entry_id": "a" * 32, "integration_domain": "homekit_controller",
            "integration_state": "loaded", "entity_disabled": False, "integration_disabled": False,
        })
        journal = result["journal"]
        self.assertEqual((journal["retained_records_in_windows"], journal["matched_records"], journal["nontext_messages_not_classified"]), (12, 6, 3))
        self.assertEqual(journal["decoded_byte_messages"], 2)
        self.assertEqual((journal["first_match"], journal["last_match"]), ("2026-11-10T06:15:00+00:00", "2026-11-10T15:40:00+00:00"))
        self.assertEqual({(row["scope"], row["category"]): row["count"] for row in journal["category_counts"]}, {
            ("entity_or_config_entry", "authentication"): 1,
            ("entity_or_config_entry", "connection_failure"): 1,
            ("entity_or_config_entry", "timeout"): 1,
            ("entity_or_config_entry", "unavailable"): 1,
            ("integration_wide_not_entity_specific", "rate_limited"): 1,
            ("integration_wide_not_entity_specific", "timeout"): 1,
            ("integration_wide_not_entity_specific", "unclassified_warning_or_error"): 1,
        })

    def test_incomplete_reads_preserve_mapping_without_exposing_errors(self):
        code, result = self.invoke()
        self.assertEqual(code, 2)
        self.assertEqual(result["mapping"]["platform"], "homekit_controller")
        self.assertEqual(result["journal"]["matched_records"], 0)
        self.assertIsNone(result["journal"]["first_match"])
        code, result = self.invoke(error=subprocess.CalledProcessError(1, ["journalctl"], stderr="private error"))
        self.assertEqual(code, 2)
        self.assertEqual(result["mapping"]["platform"], "homekit_controller")
        self.assertEqual(result["journal"], {"status": "unknown", "error_type": "CalledProcessError"})
        self.assertEqual(self.invoke(denied=True), (2, {"status": "unknown", "error_type": "ValueError"}))

    def test_recurrence_scopes_tracebacks_checker_timing_and_snapshot_are_private(self):
        args = ["--incident-start", "2026-11-01T06:59:00Z", "--incident-cutoff", "2026-11-01T07:12:00Z",
                "--recovered-at", "2026-11-01T07:05:00Z"]

        def warning(at, logger, body, level="WARNING"):
            local = datetime.fromisoformat(at.replace("Z", "+00:00")).astimezone(ZoneInfo("America/Chicago"))
            return self.record(at, f"{local:%Y-%m-%d %H:%M:%S} {level} (MainThread) [{logger}] {body}")

        byte_warning = warning("2026-11-01T07:00:00Z", "aiohomekit.controller.ip.connection",
                               "private café 192.0.2.42\nTraceback (most recent call last):\nTimeoutError")
        byte_warning["MESSAGE"] = list(byte_warning["MESSAGE"].encode())
        checker = self.record("2026-11-01T07:01:01Z", json.dumps({
            "schema_version": 1, "observed_at": "2026-11-01T07:01:00Z",
            "checks": {"critical_entities": {"status": "unhealthy", "failures": [
                {"entity_id": "climate.master_suite", "state": "unavailable"},
                {"entity_id": "private", "state": "private"},
            ]}, "repairs": {"private": "private"}},
        })) | {"_SYSTEMD_UNIT": "hass-health.service"}
        code, result = self.invoke([
            warning("2026-11-01T06:53:59.999999Z", "aiohomekit", "timeout"),
            warning("2026-11-01T06:54:00Z", "homeassistant.core", "climate.master_suite unavailable private"),
            warning("2026-11-01T06:59:59Z", "homeassistant.components.homekit_controller", "connection reset private"),
            byte_warning, checker,
            warning("2026-11-01T07:02:00Z", "aiohomekit_extra", "timeout private"),
            warning("2026-11-01T07:03:00Z", "aiohomekit", "Last ERROR: timeout", "INFO"),
            warning("2026-11-01T07:04:00Z", "aiohomekit", "private failure"),
            self.record("2026-11-01T07:04:01Z", "Traceback (most recent call last):\nTimeoutError private"),
            warning("2026-11-01T07:10:00Z", "aiohomekit", "authentication failed"),
            warning("2026-11-01T07:10:00.000001Z", "aiohomekit", "timeout"),
        ], args=args)
        self.assertEqual(code, 0)
        incident = result["incident"]
        self.assertEqual((incident["window_start"], incident["window_end"]),
                         ("2026-11-01T06:54:00+00:00", "2026-11-01T07:10:00+00:00"))
        # Fall-back crosses the repeated Chicago 01:00 hour; wall-clock subtraction would be wrong.
        self.assertEqual((incident["america_chicago_start"], incident["america_chicago_end"]),
                         ("2026-11-01T01:54:00-05:00", "2026-11-01T01:10:00-06:00"))
        self.assertTrue(incident["full_recovery_margin_included"])
        self.assertFalse(incident["truncated_at_30_minutes"])
        self.assertEqual(result["current_state"]["state"], "heat")
        self.assertEqual(result["current_state"]["last_changed"], "2026-11-01T07:02:00+00:00")
        self.assertEqual(result["transport_metadata"]["association"], "unknown")
        self.assertFalse(result["transport_metadata"]["collected"])
        journal = result["journal"]
        self.assertEqual((journal["retained_records_in_windows"], journal["matched_records"], journal["decoded_byte_messages"]), (8, 5, 1))
        self.assertEqual([event["scope"] for event in journal["events"]], [
            "entity_or_config_entry", "integration_wide_not_entity_specific",
            "homekit_library_not_entity_specific", "homekit_library_not_entity_specific",
            "homekit_library_not_entity_specific",
        ])
        self.assertEqual(journal["events"][2]["exception_types"], ["TimeoutError"])
        self.assertEqual(journal["events"][3]["categories"], ["unclassified_warning_or_error"])
        self.assertEqual(journal["checker_reports"], [{"observed_at": "2026-11-01T07:01:00+00:00",
                         "critical_entities_status": "unhealthy", "entity_failures": ["unavailable"]}])
        self.assertEqual(journal["retention_by_window"][0]["first_retained_ha_record"], "2026-11-01T06:54:00+00:00")
        self.assertEqual(journal["retention_by_window"][0]["last_retained_ha_record"], "2026-11-01T07:10:00+00:00")

    def test_recurrence_reads_oversized_reports_and_errors_without_exporting_contents(self):
        args = ["--incident-start", "2026-11-01T07:00:00Z", "--incident-cutoff", "2026-11-01T07:05:00Z"]
        unit = {"_SYSTEMD_UNIT": "hass-health.service"}
        report = {
            "schema_version": 1, "observed_at": "2026-11-01T07:01:00Z",
            "checks": {"critical_entities": {"status": "unhealthy", "failures": [
                {"entity_id": "climate.master_suite", "state": "unavailable"},
            ]}}, "private": "private" * 1000,
        }
        code, result = self.invoke([
            self.record("2026-11-01T07:01:01Z", json.dumps(report)) | unit,
            self.record("2026-11-01T07:01:02Z", "Finished private service") | unit,
            self.record("2026-11-01T07:01:03Z", json.dumps({
                "schema_version": 1, "kind": "ha_monitor_sample", "observed_at": "2026-11-01T07:01:03Z",
            })) | unit,
            self.record("2026-11-01T07:01:04Z", "{invalid private report") | unit,
            self.record("2026-11-01T07:01:05Z",
                        "2026-11-01 07:01:05 ERROR (MainThread) [aiohomekit] connection reset " + "private" * 1000),
        ], args=args)
        self.assertEqual(code, 0)
        journal = result["journal"]
        self.assertEqual(journal["checker_reports"], [{
            "observed_at": "2026-11-01T07:01:00+00:00",
            "critical_entities_status": "unhealthy", "entity_failures": ["unavailable"],
        }])
        self.assertEqual(journal["malformed_checker_records_not_classified"], 1)
        self.assertEqual(journal["nontext_messages_not_classified"], 0)
        self.assertEqual(journal["category_counts"], [{
            "scope": "homekit_library_not_entity_specific", "category": "connection_failure", "count": 1,
        }])

    def test_recurrence_device_metadata_uses_registry_link_and_stays_partial_on_denial(self):
        args = ["--incident-start", "2026-11-01T07:00:00Z", "--incident-cutoff", "2026-11-01T07:05:00Z"]
        records = [self.record("2026-11-01T07:01:00Z", "retained private")]
        code, result = self.invoke(records, args=args)
        self.assertEqual(code, 0)
        device = result["mapping"]["device"]
        self.assertEqual({key: device[key] for key in (
            "status", "manufacturer", "model", "firmware", "hardware_version", "ha_version", "transport",
        )}, {"status": "ok", "manufacturer": "ecobee", "model": "EB-STATE5-01", "firmware": "4.9.30.7",
            "hardware_version": "1.0", "ha_version": "2026.11.0", "transport": "IP"})
        for options in ({"device_id": None}, {"device_id": "../private"},
                        {"diagnostics_error": PermissionError("private")}, {"diagnostics": {}}):
            with self.subTest(options=options):
                code, partial = self.invoke(records, args=args, **options)
                self.assertEqual(code, 2)
                self.assertEqual(partial["mapping"]["device"]["status"], "unknown")
                self.assertEqual(partial["mapping"]["platform"], "homekit_controller")
                self.assertEqual(partial["current_state"]["state"], "heat")
                self.assertEqual(partial["journal"]["retained_records_in_windows"], 1)
        code, result = self.invoke(records, args=args, diagnostics={
            "home_assistant": {"version": "2026.11.0"},
            "data": {"device": {"model": "bad\nprivate", "sw_version": ["private"]},
                     "config-entry": {"data": {"Connection": "private"}}},
        })
        self.assertEqual(code, 0)
        self.assertIsNone(result["mapping"]["device"]["model"])
        self.assertIsNone(result["mapping"]["device"]["firmware"])
        self.assertEqual(result["mapping"]["device"]["transport"], "unknown")

    def test_recurrence_caps_window_and_does_not_export_unbounded_events(self):
        args = ["--incident-start", "2026-11-01T06:59:00.123456Z", "--incident-cutoff", "2026-11-01T08:00:00Z"]
        records = [self.record("2026-11-01T06:59:00.123456Z", "2026-11-01 06:59:00 ERROR (MainThread) [aiohomekit] timeout private") for _ in range(101)]
        records += [self.record("2026-11-01T07:24:00.123456Z", "retained INFO private"),
                    self.record("2026-11-01T07:24:00.123457Z", "out of bounds private")]
        code, result = self.invoke(records, args=args)
        self.assertEqual(code, 0)
        self.assertEqual(result["incident"]["window_start"], "2026-11-01T06:54:00.123456+00:00")
        self.assertEqual(result["incident"]["window_end"], "2026-11-01T07:24:00.123456+00:00")
        self.assertTrue(result["incident"]["truncated_at_30_minutes"])
        self.assertEqual(result["incident"]["recovery_status"], "unrecovered_at_cutoff_as_reported")
        journal = result["journal"]
        self.assertEqual((journal["retained_records_in_windows"], journal["matched_records"], len(journal["events"]), journal["matching_events_not_exported"]), (102, 101, 100, 1))
        self.assertEqual(journal["category_counts"], [{"scope": "homekit_library_not_entity_specific", "category": "timeout", "count": 101}])

    def test_recurrence_invalid_bounds_and_partial_reads_do_not_claim_health(self):
        valid = ["--incident-start", "2026-11-01T06:59:00Z", "--incident-cutoff", "2026-11-01T07:02:00Z"]
        for args in (
            valid[:2], [*valid, "--recovered-at", "2026-11-01T07:03:00Z"],
            [*valid[:3], "2026-11-01T06:58:00Z"],
            ["--incident-start", "2026-11-01T06:59:00-06:00", *valid[2:]],
            ["--incident-start", "2026-11-01T06:59:00", *valid[2:]],
            [*valid[:3], "2099-11-01T07:02:00Z"],
        ):
            with self.subTest(args=args):
                self.assertEqual(self.invoke(args=args), (2, {"status": "unknown", "error_type": "ValueError"}))
        code, result = self.invoke(args=[*valid, "--recovered-at", "2026-11-01T07:01:00Z"])
        self.assertEqual(code, 2)
        self.assertFalse(result["incident"]["full_recovery_margin_included"])
        self.assertEqual(result["journal"]["retention_by_window"][0]["retained_ha_records"], 0)
        code, result = self.invoke([self.record("2026-11-01T07:00:00Z", "retained private")],
                                   args=valid, state_error=OSError("private 192.0.2.42"))
        self.assertEqual(code, 2)
        self.assertEqual(result["current_state"], {"status": "unknown", "error_type": "OSError"})
        self.assertEqual(result["mapping"]["integration_domain"], "homekit_controller")
        self.assertEqual(result["journal"]["retained_records_in_windows"], 1)


class HaMonitorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.key = Path(temp.name) / "key"
        self.key.write_text("private-ha-token")
        self.ready = Path(temp.name) / "state" / "nuc-ha-runtime-gatus.ready"
        self.ready.parent.mkdir()
        self.ready.touch()
        self.now = datetime.now(UTC)
        self.status = Path(temp.name) / "status.json"
        self.samples = [
            {"schema_version": 1, "kind": "ha_monitor_sample", "observed_at": (self.now - timedelta(seconds=seconds + 1)).isoformat(), "success": True, "service_result": "success"}
            for seconds in (0, 120)
        ]
        self.status.write_text(json.dumps(self.samples[0]))
        self.probes = [
            {"success": True, "timestamp": (self.now - timedelta(seconds=seconds)).isoformat(), "hostname": "private-address", "errors": ["private-error"]}
            for seconds in (0, 120)
        ]
        self.reports = [
            {"schema_version": 1, "observed_at": (self.now - timedelta(seconds=seconds + 2)).isoformat(),
             "status": "healthy", "checks": {"repairs": {"status": "healthy", "issues": ["private-HA-report"]}}}
            for seconds in (120, 0)
        ]
        self.alert_logs = []
        self.timer_active = True
        self.server_active = True
        self.api_failure = False
        self.served_status = "healthy"

    def api(self, url, **_kwargs):
        self.assertIsInstance(url, str)  # No Request carrying a POST or credentials.
        if url in {"http://127.0.0.1:8084/health", "http://127.0.0.1:8126/health"}:
            if self.api_failure:
                raise HTTPError(url, 503, "private-reason", {}, io.BytesIO(b"private-response"))
            response = io.StringIO(json.dumps({"status": "UP", "pending": 0, "credential": "private"}))
            response.status, response.headers = 200, {"Content-Type": "application/json"}
            return response
        if url == "http://127.0.0.1:8124/health":
            body = json.dumps({"status": self.served_status, "extra": "private-response"})
            if self.served_status != "healthy":
                raise HTTPError(url, 503, "private-reason", {}, io.BytesIO(body.encode()))
            response = io.StringIO(body)
            response.status = 200
            return response
        self.assertTrue(url.startswith("http://127.0.0.1:8084/"))
        if self.api_failure:
            raise HTTPError(url, 503, "private-reason", {}, io.BytesIO(b"private-response"))
        response = io.StringIO(json.dumps({"results": self.probes, "events": [{"timestamp": self.now.isoformat(), "type": "HEALTHY", "extra": "private"}]}))
        response.status = 200
        return response

    def command(self, args, **_kwargs):
        if args[0] == "ss":
            listeners = {
                "sport = :8084": 'LISTEN 127.0.0.1:8084 users:(("gatus",pid=123,fd=4))',
                "sport = :51826": 'LISTEN *:51826 users:(("node",pid=456,fd=7))',
                "sport = :8581": "",
            }
            return subprocess.CompletedProcess(args, 0, listeners[args[-1]])
        if args[:2] == ["systemctl", "show"]:
            return subprocess.CompletedProcess(args, 0, "ActiveState=active\nMainPID=0\nNRestarts=0")
        if args[0] == "journalctl":
            if "-k" in args:
                return subprocess.CompletedProcess(args, 0, "")
            records = self.reports + self.samples if args[2] == "hass-health.service" else self.alert_logs
            return subprocess.CompletedProcess(args, 0, "\n".join(map(json.dumps, records)))
        active = self.timer_active if args[-1] == "hass-health.timer" else self.server_active
        return subprocess.CompletedProcess(args, 0 if active else 3)

    def invoke(self, action, *extra):
        output = io.StringIO()
        with patch("urllib.request.urlopen", side_effect=self.api), patch("subprocess.run", side_effect=self.command), patch("sys.stdout", output), patch("sys.argv", ["monitor-gatus.py", action, "--token-file", str(self.key), "--ready-file", str(self.ready), "--status-file", str(self.status), *extra]):
            with self.assertRaises(SystemExit) as exit_status:
                runpy.run_path(str(ROOT / "modules/services/hass/monitor-gatus.py"), run_name="__main__")
        self.assertNotIn("private", output.getvalue())
        return exit_status.exception.code, json.loads(output.getvalue())

    def test_incident_distinguishes_ports_and_filters_bounded_journal(self):
        self.served_status = "unhealthy"
        self.alert_logs = [{
            "_SYSTEMD_UNIT": "home-assistant.service",
            "__REALTIME_TIMESTAMP": str(int(self.now.timestamp() * 1_000_000)),
            "MESSAGE": list(b"[homeassistant.components.matter] ConnectionRefusedError: connection refused private 192.0.2.42"),
        }]
        code, incident = self.invoke("incident")
        self.assertEqual(code, 0)
        self.assertEqual(incident["http"]["8084"]["http_status"], 200)
        self.assertEqual(incident["http"]["8084"]["body"]["status"], "UP")
        self.assertEqual(incident["http"]["8124"]["http_status"], 503)
        self.assertEqual(incident["http"]["8124"]["body"], {"status": "unhealthy"})
        self.assertEqual(incident["gatus_listener_processes"], [{"name": "gatus", "pid": 123}])
        event = incident["journal"]["events"][0]
        self.assertEqual(event["component_domains"], ["matter"])
        self.assertIn("connection_refused", event["categories"])
        self.assertEqual(event["exception_classes"], ["ConnectionRefusedError"])
        self.assertEqual(incident["journal"]["nontext_omissions"], 0)
        self.assertEqual(incident["homebridge_listeners"], {"51826": [{"name": "node", "pid": 456}], "8581": []})
        self.assertIn("homebridge.service", incident["units"])
        self.assertEqual(datetime.fromisoformat(incident["until"]) - datetime.fromisoformat(incident["since"]), timedelta(hours=2))
        self.alert_logs = [{
            "_SYSTEMD_UNIT": "homebridge.service",
            "__REALTIME_TIMESTAMP": str(int(self.now.timestamp() * 1_000_000)),
            "MESSAGE": "Homebridge v1.11.1 (HAP v0.14.0) (Homebridge CAD8) is running on port 51826. private",
        }]
        code, incident = self.invoke("incident")
        self.assertEqual(code, 0)
        self.assertEqual(incident["homebridge_advertisements"], [{"name": "Homebridge CAD8", "port": 51826}])
        self.assertEqual(incident["journal"]["events"][0]["categories"], ["homebridge_listening"])
        log = self.key.parent / "homebridge.log"
        package_frame = "/nix/store/" + "a" * 32 + "-homebridge-2.1.0/lib/node_modules/homebridge/lib/server.js"
        log.write_bytes(b"EADDRINUSE before bounded tail\n" + b"x" * 70000 +
                        ("\nCould not find Homebridge. private PIN 123-45-678\nCannot find module private\n"
                         "\x1b[32mHomebridge\x1b[0m is running on port \x1b[36m51826\x1b[0m\n"
                         "TypeError: private\n    at " + package_frame + ":123:45\n"
                         "Error: ENOENT private /var/lib/homebridge/private.js:1:2\n"
                         "Homebridge process ended. Code: 1, signal: null.\n").encode())
        original_open = Path.open
        def bounded_log(path, *args, **kwargs):
            return original_open(log if str(path) == "/var/lib/homebridge/homebridge.log" else path, *args, **kwargs)
        with patch("pathlib.Path.open", bounded_log):
            code, incident = self.invoke("incident")
        self.assertEqual(code, 0)
        self.assertEqual(incident["homebridge_log"]["categories"], {
            "homebridge_missing": 1, "module_missing": 1, "bridge_listening": 1, "child_exit": 1, "startup_error": 2})
        self.assertNotIn("123-45-678", json.dumps(incident))
        self.assertEqual(incident["homebridge_log"]["advertisements"], [])
        self.assertEqual(incident["homebridge_log"]["advertised_ports"], [51826])
        self.assertEqual(incident["homebridge_log"]["error_codes"], ["ENOENT"])
        self.assertEqual(incident["homebridge_log"]["child_exit_codes"], [["1", "null"]])
        self.assertEqual(incident["homebridge_log"]["exception_classes"], ["Error", "TypeError"])
        self.assertEqual(incident["homebridge_log"]["package_frames"], [{"path": package_frame, "line": 123, "column": 45}])

    def test_status_identifies_allowlisted_failures_without_exposing_journals(self):
        self.reports[0]["checks"]["critical_entities"] = {
            "status": "unhealthy", "failures": [
                {"entity_id": "climate.master_suite", "state": "unavailable", "attributes": "private"},
                {"entity_id": "sensor.private", "state": "unknown"},
            ],
        }
        stamp = str(int(self.now.timestamp() * 1_000_000))
        self.alert_logs = [
            {"_SYSTEMD_UNIT": "gatus-email.service", "__REALTIME_TIMESTAMP": stamp, "MESSAGE": "Email delivery: email-http-409"},
            {"_SYSTEMD_UNIT": "gatus-email.service", "__REALTIME_TIMESTAMP": stamp, "MESSAGE": "Email delivery: private-response"},
            {"_SYSTEMD_UNIT": "gatus.service", "__REALTIME_TIMESTAMP": stamp, "MESSAGE": "[watchdog.durableAlert] Receiver rejected pending transition for endpoint=smart-home_home-assistant-runtime route=gatus-email"},
            {"_SYSTEMD_UNIT": "gatus.service", "__REALTIME_TIMESTAMP": stamp, "MESSAGE": "private-unrelated-message"},
        ]
        code, result = self.invoke("status")
        self.assertEqual(code, 0)
        self.assertEqual(result["critical_entity_failures"], [{
            "observed_at": self.reports[0]["observed_at"], "entity_id": "climate.master_suite", "state": "unavailable",
        }])
        self.assertEqual([event["category"] for event in result["alert_journal"]["errors"]],
                         ["email-http-409", "unclassified_email_error", "producer_receiver_rejected"])
        self.assertEqual(result["alert_journal"]["retained_records"], {"gatus-email.service": 2, "gatus.service": 2})
        self.assertIn("absence of errors is not delivery proof", result["alert_journal"]["provider_receipts"])

    def test_setup_arms_only_after_local_backend_and_credential_validation(self):
        self.ready.unlink()
        self.api_failure = True
        self.assertEqual(self.invoke("setup")[0], 2)
        self.assertFalse(self.ready.exists())
        self.api_failure = False
        code, report = self.invoke("setup")
        self.assertEqual(code, 0)
        self.assertTrue(self.ready.is_file())
        self.assertTrue(report["provisioned"])
        self.assertEqual(self.invoke("setup")[0], 0)

    def test_missing_credential_cannot_arm_monitor(self):
        self.ready.unlink()
        self.key.unlink()
        self.assertEqual(self.invoke("setup")[0], 2)
        self.assertFalse(self.ready.exists())

    def test_live_verification_requires_recent_reports_pings_and_active_timer(self):
        code, report = self.invoke("status", "--require-live")
        self.assertEqual(code, 0)
        self.assertEqual(report["probe_report_correlation"], {"success_healthy": 2})
        self.assertEqual(report["journal"]["statuses"], {"healthy": 2})
        self.timer_active = False
        self.assertEqual(self.invoke("status", "--require-live")[0], 1)
        self.timer_active = True
        self.server_active = False
        self.assertEqual(self.invoke("status", "--require-live")[0], 1)
        self.server_active = True
        self.probes[0]["timestamp"] = (self.now - timedelta(minutes=6)).isoformat()
        self.probes[1]["timestamp"] = (self.now - timedelta(minutes=7)).isoformat()
        self.assertEqual(self.invoke("status", "--require-live")[0], 1)

    def test_backend_errors_are_sanitized(self):
        self.api_failure = True
        code, report = self.invoke("status")
        self.assertEqual(code, 2)
        self.assertEqual(report["error_type"], "HTTPError")
        self.assertEqual(report["http_status"], 503)

    def test_diagnostics_distinguish_healthy_sample_from_unreadable_http_sample(self):
        self.served_status = "unknown"
        self.probes[0]["success"] = False
        code, report = self.invoke("status")
        self.assertEqual(code, 0)
        self.assertEqual(report["local_status"]["status"], "healthy")
        self.assertEqual(report["local_http"], {"http_status": 503, "status": "unknown"})
        self.assertEqual(report["probe_report_correlation"]["failure_healthy"], 1)
        self.probes[0]["success"] = True
        self.assertEqual(self.invoke("status", "--require-live")[0], 1)
        self.served_status = "private-unexpected-status"
        self.assertEqual(self.invoke("status")[1]["local_http"]["status"], "invalid")

    def test_read_only_status_cannot_arm_an_unprovisioned_timer(self):
        self.ready.unlink()
        code, report = self.invoke("status", "--require-live")
        self.assertEqual(code, 1)
        self.assertFalse(report["provisioned"])
        self.assertFalse(self.ready.exists())
        self.assertEqual(self.invoke("setup")[0], 0)
        self.assertEqual(self.invoke("status", "--require-live")[0], 0)
        # Several Gatus probes of a single completion are not two timer runs.
        self.samples = self.samples[:1]
        self.assertEqual(self.invoke("status", "--require-live")[0], 1)

    def test_signal_correlation_distinguishes_false_alarms_and_coverage_gaps(self):
        self.probes[0]["success"] = False
        self.probes[1]["timestamp"] = (self.now - timedelta(minutes=10)).isoformat()
        code, report = self.invoke("status")
        self.assertEqual(code, 0)
        self.assertEqual(report["probe_report_correlation"], {"failure_healthy": 1, "success_stale_or_missing_sample": 1})
        self.reports[-1]["status"] = "unhealthy"
        self.reports[-1]["checks"]["integrations"] = {"status": "unhealthy"}
        self.samples[0]["success"] = False
        self.samples[0]["service_result"] = "exit-code"
        _, report = self.invoke("status")
        self.assertEqual(report["probe_report_correlation"]["failure_unhealthy"], 1)
        self.assertEqual(report["journal"]["failing_checks"], {"integrations": 1})
        self.assertEqual(report["failed_samples_not_observed"], 0)
        self.samples[0]["service_result"] = "timeout"
        self.assertEqual(self.invoke("status")[1]["probe_report_correlation"]["failure_timeout"], 1)
        self.probes = self.probes[1:]
        self.assertEqual(self.invoke("status")[1]["failed_samples_not_observed"], 1)

    def test_probe_coverage_distinguishes_complete_truncated_gapped_and_stopped_history(self):
        complete = [
            {"timestamp": (self.now - timedelta(minutes=minutes)).isoformat(), "success": True}
            for minutes in range(60)
        ]
        for state, probes in (
            ("complete", complete),
            ("truncated", complete[:-1]),
            ("gapped", complete[:29] + complete[30:]),
            ("stopped", complete[2:]),
            ("empty", []),
        ):
            with self.subTest(state=state):
                self.probes = probes
                code, report = self.invoke("status", "--since-hours", "1")
                self.assertEqual(code, 0)
                coverage = report["probe_coverage"]
                self.assertEqual(coverage["complete"], state == "complete")
                self.assertEqual(coverage["probes"], len(probes))
                self.assertEqual(coverage["gaps_over_90_seconds"], int(state == "gapped"))
                if state == "gapped":
                    self.assertEqual(coverage["longest_gap_seconds"], 120)
                if state == "empty":
                    self.assertIsNone(coverage["leading_gap_seconds"])
                    self.assertIsNone(coverage["trailing_gap_seconds"])

    def test_publish_covers_success_exit_code_timeout_and_signal(self):
        for result, status, published in (
            ("success", "0", "success"),
            # The unit accepts these checker results, but they are not healthy.
            ("success", "1", "exit-code"),
            ("success", "2", "exit-code"),
            ("exit-code", "3", "exit-code"),
            ("timeout", "TERM", "timeout"),
            ("signal", "KILL", "signal"),
        ):
            with self.subTest(result=result, status=status), \
                    patch.dict(os.environ, {"SERVICE_RESULT": result, "EXIT_STATUS": status}):
                code, report = self.invoke("publish")
                self.assertEqual(code, 0)
                self.assertEqual(report["service_result"], published)
                self.assertEqual(report["success"], published == "success")
                self.assertEqual(json.loads(self.status.read_text()), report)
                self.assertEqual(self.status.stat().st_mode & 0o777, 0o644)

    def test_http_status_rejects_failed_missing_invalid_stale_and_future_samples(self):
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            port = reservation.getsockname()[1]
        process = subprocess.Popen(
            [sys.executable, str(ROOT / "modules/services/hass/monitor-gatus.py"), "serve", "--port", str(port), "--status-file", str(self.status)],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
        try:
            url = f"http://127.0.0.1:{port}/health"
            deadline = time.monotonic() + 5
            while True:
                try:
                    with urlopen(url, timeout=1) as response:
                        self.assertEqual(response.status, 200)
                        self.assertEqual(set(json.load(response)), {"status", "fresh", "sampled_at"})
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(0.01)
            for state in ("failure", "missing", "invalid", "invalid_timestamp", "stale", "future"):
                with self.subTest(state=state):
                    sample = self.samples[0].copy()
                    if state == "failure":
                        sample["success"] = False
                    if state == "invalid_timestamp":
                        sample["observed_at"] = 42
                    if state in ("stale", "future"):
                        sample["observed_at"] = (datetime.now(UTC) + timedelta(seconds=-301 if state == "stale" else 60)).isoformat()
                    self.status.write_text(json.dumps(sample))
                    if state == "missing":
                        self.status.unlink()
                    if state == "invalid":
                        self.status.write_text("not JSON")
                    with self.assertRaises(HTTPError) as error:
                        urlopen(url, timeout=1)
                    self.assertEqual(error.exception.code, 503)
                    body = json.load(error.exception)
                    self.assertNotEqual(body["status"], "healthy")
                    error.exception.close()
            self.status.write_text(json.dumps(self.samples[0]))
            with urlopen(url, timeout=1) as response:
                self.assertEqual(response.status, 200)
            with self.subTest(state="stalled_client"), socket.create_connection(("127.0.0.1", port)) as stalled:
                stalled.sendall(b"GET /health HTTP/1.1\r\nHost: localhost\r\n")
                # An unfinished request must not wedge every subsequent probe.
                with urlopen(url, timeout=8) as response:
                    self.assertEqual(response.status, 200)
        finally:
            process.terminate()
            process.communicate(timeout=5)


if __name__ == "__main__":
    unittest.main()
