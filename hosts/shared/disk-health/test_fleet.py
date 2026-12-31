import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import disks
import fleet


class FleetTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.evidence = dict(host="unas", issues=[], timestamp=10000, serials=["disk"])
        self.device = dict(
            host_id="unas",
            serial_number="disk",
            device_status=0,
            scrutiny_uuid="22fbfae7-cc84-5a7f-bba7-af93ce97ac5c",
            model_name="SATA SSD",
            rotational_speed=0,
            archived=False,
        )
        self.smart = {"collector_date": "1970-01-01T02:46:40Z"}
        self.attrs = {"170": dict(status=0, raw_string="0/81", value=100, thresh=10)}
        self.history = [dict(date="1970-01-01T03:00:00Z", attrs=self.attrs, temp=41)]

    def report(self):
        (self.directory / "unas.json").write_text(json.dumps(self.evidence))
        summary = {"summary": {"id": dict(device=self.device, smart=self.smart)}}
        with patch.object(fleet, "api", side_effect=[summary, {"smart_results": self.history}]):
            report = fleet.fleet({"unas": {"disk": "system"}}, self.directory, 10000)
        return report["healthy"], report["hosts"]["unas"]["disks"][0]

    def test_inland_failure_overrides_remaining_life(self):
        self.assertTrue(self.report()[0])
        self.attrs["170"].update(when_failed="now", raw_string="137/146", status=1)
        self.attrs["231"] = dict(status=0, raw_value=68)
        healthy, disk = self.report()
        self.assertFalse(healthy)
        self.assertIn("attribute 170 failing now", disk["issues"])

    def test_crc_history_distinguishes_no_baseline_stable_and_increasing(self):
        self.device.update(device_status=2, rotational_speed=5400)
        self.attrs["199"] = dict(status=4, raw_value=17)
        healthy, disk = self.report()
        self.assertTrue(healthy)
        self.assertIsNone(disk["crc_delta"])
        self.assertIn("advisory", disk)
        self.history.insert(
            0, dict(date="1969-12-31T03:00:00Z", temp=39, attrs={"199": dict(status=4, raw_value=17)})
        )
        self.assertEqual(self.report()[1]["crc_delta"], 0)
        self.attrs["199"]["raw_value"] = 25
        healthy, disk = self.report()
        self.assertFalse(healthy)
        self.assertEqual(disk["crc_delta"], 8)

    def test_fresh_history_bucket_does_not_mask_stale_sample_or_disappearance(self):
        self.smart.update(collector_date="1970-01-01T01:46:40Z", temp=56)
        self.evidence["serials"] = ["replacement"]
        healthy, disk = self.report()
        self.assertFalse(healthy)
        self.assertNotIn("temp", disk)
        self.assertIn("expected disk missing", disk["issues"])
        self.assertIn("stale SMART sample or clock skew", disk["issues"])

    def test_unobserved_and_failed_are_never_healthy(self):
        self.evidence["timestamp"] -= 721
        self.assertFalse(self.report()[0])
        self.evidence["timestamp"] = 10000
        self.device["device_status"] = 1
        self.assertFalse(self.report()[0])
        self.device.update(device_status=0, host_id="different-host")
        self.assertIn("no SMART sample", self.report()[1]["issues"])

    def test_thermal_review_excludes_missed_polls_and_preserves_hourly_peaks(self):
        path = self.directory / "temperatures.json"
        path.write_text(json.dumps({"disk": [[14399, 80], [14400, 49], [15300, 56], [16200, 50]]}))
        disk = dict(
            serial="disk",
            role="bulk mirror",
            model="WD",
            rotational=True,
            issues=[],
            collector_date="1970-01-02T04:00:00Z",
            temp=55,
        )
        peer = dict(disk, serial="other", temp=47)
        report = dict(timestamp=100800, hosts={"unas": dict(issues=[], disks=[disk, peer])})
        fleet.record_temperatures(report, path)
        fleet.record_temperatures(report, path)
        output = io.StringIO()
        with (
            patch("socket.gethostname", return_value="nuc-home"),
            patch("time.time", return_value=100800),
            patch.object(Path, "read_bytes", return_value=json.dumps(report).encode()),
            patch("sys.argv", ["hey disks", "unas", "--thermal", "--since", "1d", "--json"]),
            redirect_stdout(output),
        ):
            self.assertEqual(disks.main(), 0)
        first, second = json.loads(output.getvalue())["hosts"]["unas"]["disks"]
        self.assertIn("cooling_advisory", first)
        self.assertNotIn("cooling_advisory", second)
        self.assertEqual(first["thermal"]["mirror_delta_c"], 8)
        self.assertEqual(second["thermal"]["mirror_delta_c"], -8)
        self.assertIsNone(second["thermal"]["hours_at_least_55c"])
        stats = first["thermal"]
        self.assertEqual(stats["samples"], 4)
        self.assertEqual(stats["hourly_peaks_c"], {"1970-01-01T04:00Z": 56, "1970-01-02T04:00Z": 55})
        self.assertEqual(stats["observed_hours"], 0.5)
        self.assertEqual(stats["hours_at_least_50c"], 0.38)
        self.assertEqual(stats["hours_at_least_55c"], 0.25)
