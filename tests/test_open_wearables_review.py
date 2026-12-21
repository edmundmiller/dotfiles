import runpy
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

collector = runpy.run_path(str(Path(__file__).parents[1] / "scripts/open-wearables-review.py"))
summarize = collector["summarize"]


class RecoveryReview(unittest.TestCase):
    def test_personal_medians_and_coverage_without_exporting_readings(self):
        today = date(2026, 12, 21)
        daily = [{"metric": "hrv", "date": (today - timedelta(days=i)).isoformat(),
                  "value": [3, 5, 7, 100][i] if i < 4 else 6}
                 for i in [0, 1, 2, 3, *range(7, 21)]]
        evidence = {"connections": 1, "through": today.isoformat(), "syncFresh": True, "daily": daily}
        report = summarize(evidence, datetime(2026, 12, 21, 23, tzinfo=timezone.utc))
        self.assertEqual(report["trends"], [
            {"metric": "sleepHours", "recentDays": 0, "baselineDays": 0, "latestDate": None, "trend": "unknown"},
            {"metric": "restingHeartRate", "recentDays": 0, "baselineDays": 0, "latestDate": None, "trend": "unknown"},
            {"metric": "hrv", "recentDays": 4, "baselineDays": 14, "latestDate": "2026-12-21", "trend": "unchanged"},
        ])
        self.assertNotIn("value", str(report))
        for change in ({"syncFresh": False}, {"daily": daily[1:]}, {"daily": daily[:-1]}):
            self.assertEqual(summarize({**evidence, **change}, datetime.now(timezone.utc))["trends"][2]["trend"], "unknown")
        with self.assertRaises(ValueError):
            summarize({**evidence, "connections": 2}, datetime.now(timezone.utc))

    def test_diagnostics_do_not_export_readings_or_raw_journals(self):
        evidence = {"through": "2026-12-21", "connections": 1, "syncFresh": True,
                    "sources": [], "daily": [{"value": 987654321}]}
        with patch("subprocess.run", side_effect=[
            CompletedProcess([], 0, "a" * 40, ""),
            CompletedProcess([], 0, '{"__REALTIME_TIMESTAMP":"1797889233000000","MESSAGE":"apple_sdk_batch_received private=987654321"}', ""),
            CompletedProcess([], 0, '{"MESSAGE":"process_sdk_upload succeeded private=987654321"}', ""),
            CompletedProcess([], 0, "0\n", ""),
        ]):
            result = collector["diagnostics"](evidence)
        self.assertNotIn("987654321", str(result))
        self.assertNotIn("daily", result)
        self.assertEqual(result["logs"][0]["batches"], 1)
        self.assertEqual(result["logs"][1]["succeeded"], 1)
        self.assertEqual(result["queued"], 0)


if __name__ == "__main__":
    unittest.main()
