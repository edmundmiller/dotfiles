import contextlib
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1]
OBSERVER = runpy.run_path(str(ROOT / "bin/meshify-standby-observer"))
GLOBALS = OBSERVER["main"].__globals__


class MeshifyStandbyObserverTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.environment = patch.dict(os.environ, {
            "XDG_STATE_HOME": str(self.root / "state"),
            "XDG_CONFIG_HOME": str(self.root / "config"),
        })
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.now = 10000
        self.clock = patch("time.time", side_effect=lambda: self.now)
        self.clock.start()
        self.addCleanup(self.clock.stop)
        self.remote = {"reachable": True, "state": "quiet", "reason": "idle", "suspend_count": 4}
        self.delivery = Mock(return_value=False)
        self.boundaries = patch.dict(GLOBALS, {
            "sample_meshify_standby": lambda: {"timestamp": self.now, **self.remote},
            "post_standby_alert": self.delivery,
        })
        self.boundaries.start()
        self.addCleanup(self.boundaries.stop)

    def command(self, *arguments):
        output = io.StringIO()
        with patch.object(sys, "argv", ["observer", *arguments]), contextlib.redirect_stdout(output):
            code = OBSERVER["main"]()
        return code, json.loads(output.getvalue()) if output.getvalue() else None

    def sample(self, at):
        self.now = at
        code, state = self.command("sample")
        self.assertEqual(code, 0)
        return state

    def test_30_minutes_delivery_retry_and_exact_id_acknowledgment(self):
        for now in range(10000, 11800, 300):
            self.assertFalse(self.sample(now)["notify"])
        pending = self.sample(11800)
        self.assertTrue(pending["notify"])
        incident_id = pending["incident"]["id"]
        self.assertIsNone(pending["incident"]["acknowledged_at"])
        self.assertEqual(self.delivery.call_args.args[1:], (incident_id, "idle", 30))
        self.remote["reason"] = "different reason on retry"
        retried = self.sample(12100)
        self.assertEqual(retried["incident"]["id"], incident_id)
        self.assertTrue(retried["notify"])
        self.assertEqual(self.delivery.call_args.args[1:], (incident_id, "idle", 30))
        self.delivery.return_value = True
        accepted = self.sample(12400)
        self.assertFalse(accepted["notify"])
        self.assertEqual(accepted["incident"]["acknowledged_at"], 12400)
        self.sample(12700)
        self.assertEqual(self.delivery.call_count, 3)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.command("ack", "wrong-id")[0], 2)
        self.assertEqual(self.command("ack", incident_id)[1]["incident"]["acknowledged_at"], 12400)

    def test_activity_errors_and_gaps_reset_continuity(self):
        self.sample(10000)
        self.sample(10300)
        self.remote["state"] = "error"
        self.assertEqual(self.sample(10600)["continuous_since"], 10000)
        for reset in ("active", "busy", "unreachable"):
            self.remote.update(state=reset, reachable=reset != "unreachable")
            self.assertIsNone(self.sample(self.now + 300)["continuous_since"])
            self.remote.update(state="quiet", reachable=True)
            start = self.now + 300
            self.assertEqual(self.sample(start)["continuous_since"], start)
        self.assertEqual(self.sample(self.now + 450)["continuous_since"], start)
        after_gap = self.now + 451
        self.assertEqual(self.sample(after_gap)["continuous_since"], after_gap)
        self.now += 451
        self.assertTrue(self.command("status", "--json")[1]["observer_stale"])
        self.assertFalse(self.command("status")[1]["notify"])

    def test_offline_never_confirms_suspend_and_count_changes_reset(self):
        self.sample(10000)
        self.remote.update(reachable=False, state="unreachable")
        self.assertIsNone(self.sample(10300)["suspend_confirmed_at"])
        self.remote.update(reachable=True, state="quiet")
        self.assertIsNone(self.sample(10600)["suspend_confirmed_at"])
        self.remote["suspend_count"] = 5
        resumed = self.sample(10900)
        self.assertEqual(resumed["suspend_confirmed_at"], 10900)
        self.assertIsNone(resumed["continuous_since"])
        self.assertEqual(self.sample(11200)["continuous_since"], 11200)
        self.remote["suspend_count"] = 0
        restarted = self.sample(11500)
        self.assertIsNone(restarted["continuous_since"])
        self.assertEqual(restarted["suspend_confirmed_at"], 10900)

    def test_remote_freshness_boundary_and_stale_count_not_trusted(self):
        self.remote.update(timestamp=9820, state="active")
        self.assertEqual(self.sample(10000)["observation"]["state"], "active")
        self.remote["suspend_count"] = 99
        stale = self.sample(10001)
        self.assertEqual(stale["observation"]["state"], "stale")
        self.assertEqual(stale["suspend_count"], 4)
        self.assertIsNone(stale["suspend_confirmed_at"])
        for at in range(10301, 11802, 300):
            stale = self.sample(at)
        self.assertTrue(stale["notify"])
        self.assertIn("stale", self.delivery.call_args.args[2])

    def test_config_is_private_and_test_alert_does_not_create_incident(self):
        transfer = self.root / "transfer.json"
        transfer.write_text(json.dumps({"url": "https://example.invalid/webhook", "token": "dummy"}))
        self.assertTrue(self.command("configure-alert", str(transfer))[1]["configured"])
        credentials = self.root / "config/meshify-standby-observer/alert.json"
        self.assertEqual(credentials.stat().st_mode & 0o777, 0o600)
        self.delivery.return_value = True
        code, result = self.command("test-alert")
        self.assertEqual(code, 0)
        self.assertTrue(result["test"])
        self.assertTrue(result["accepted"])
        self.assertTrue(result["id"].startswith("test-"))
        self.assertEqual(self.delivery.call_args.kwargs, {"test": True})
        self.assertFalse((self.root / "state/meshify-standby-observer/state.json").exists())

    def test_pinned_standby_transport_rejects_invalid_schema(self):
        real_sample = OBSERVER["sample_meshify_standby"]
        payload = {"timestamp": 10000, "state": "quiet", "reason": "idle", "suspend_count": True}
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, json.dumps(payload).encode())) as ssh:
            self.assertEqual(real_sample()["state"], "error")
        args = ssh.call_args.args[0]
        self.assertEqual(args[-2:], ["edmundmiller@100.81.11.67", "standby"])
        for pinned in ("-oBatchMode=yes", "-oIdentityAgent=none", "-oIdentitiesOnly=yes", "-oStrictHostKeyChecking=yes", "-oUpdateHostKeys=no", "-oGlobalKnownHostsFile=/dev/null"):
            self.assertIn(pinned, args)
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 255)), patch("socket.create_connection", side_effect=OSError):
            offline = real_sample()
        self.assertFalse(offline["reachable"])
        self.assertNotIn("suspend_count", offline)

    def test_https_alert_body_and_failure_contract(self):
        credentials = self.root / "credentials.json"
        credentials.write_text(json.dumps({"url": "https://example.invalid/hook", "token": "dummy"}))
        opener = Mock()
        opener.open.return_value.__enter__ = Mock(return_value=Mock(status=202))
        opener.open.return_value.__exit__ = Mock(return_value=False)
        with patch("urllib.request.build_opener", return_value=opener):
            self.assertTrue(OBSERVER["post_standby_alert"](credentials, "incident-7", "quiet", 35))
            request = opener.open.call_args.args[0]
            self.assertEqual(request.method, "POST")
            self.assertEqual(request.get_header("Authorization"), "Bearer dummy")
            self.assertEqual(request.get_header("Idempotency-key"), "incident-7")
            self.assertEqual(json.loads(request.data), {"id": "incident-7", "reason": "quiet", "minutes": 35, "test": False})
            opener.open.side_effect = OSError("not logged")
            self.assertFalse(OBSERVER["post_standby_alert"](credentials, "incident-7", "quiet", 35))


if __name__ == "__main__":
    unittest.main()
