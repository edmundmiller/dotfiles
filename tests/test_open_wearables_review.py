import json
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
        daily = [{"metric": "hrv", "source": "watch", "date": (today - timedelta(days=i)).isoformat(),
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

    def test_fresh_source_wins_without_borrowing_another_sources_baseline(self):
        today = date(2026, 12, 21)
        daily = [{"metric": "sleepHours", "source": source,
                  "date": (today - timedelta(days=i)).isoformat(), "value": 8}
                 for source, days in (("phone", range(2, 35)), ("watch", range(1, 13))) for i in days]
        evidence = {"connections": 1, "through": today.isoformat(), "syncFresh": True, "daily": daily}
        sleep = summarize(evidence, datetime.now(timezone.utc))["trends"][0]
        self.assertEqual(sleep, {"metric": "sleepHours", "recentDays": 6, "baselineDays": 6,
                                 "latestDate": "2026-12-20", "trend": "unknown"})

    def test_diagnostics_do_not_export_readings_or_raw_journals(self):
        evidence = {"through": "2026-12-21", "connections": 1, "syncFresh": True,
                    "sources": [{"metric": "hrv", "source": 1, "key": "private-source"}],
                    "daily": [{"metric": "hrv", "source": "private-source", "date": "2026-12-20", "value": 987654321}]}
        def event(item):
            return json.dumps({"__REALTIME_TIMESTAMP": "1797889233000000", "MESSAGE": json.dumps({
                "provider": "apple", "private": "987654321", **item})})
        with patch("subprocess.run", side_effect=[
            CompletedProcess([], 0, "a" * 40, ""),
            CompletedProcess([], 0, "\n".join([
                event({"action": "apple_sdk_batch_received"}),
                event({"action": "sdk_logs_received", "native_data_type": "HKQuantityTypeIdentifierRestingHeartRate",
                       "success": True, "record_count": 0}),
            ]), ""),
            CompletedProcess([], 0, "\n".join([
                '{"MESSAGE":"process_sdk_upload succeeded private=987654321"}',
                event({"action": "apple_sdk_import_complete", "incoming_records": 17, "incoming_sleep": 2, "sleep_saved": 1}),
                event({"action": "apple_sdk_records_dropped", "dropped_count": 3, "first_error_msg": "987654321"}),
                event({"action": "apple_sdk_validation_failed"}),
                event({"action": "apple_sdk_import_failed"}),
            ]), ""),
            CompletedProcess([], 0, "0\n", ""),
            CompletedProcess([], 1, "", ""),
        ]):
            result = collector["diagnostics"](evidence)
        self.assertNotIn("987654321", str(result))
        self.assertNotIn("private-source", str(result))
        self.assertNotIn("daily", result)
        self.assertTrue(result["sources"][0]["selected"])
        self.assertEqual(result["logs"][0]["batches"], 1)
        self.assertEqual(result["logs"][1]["succeeded"], 1)
        self.assertEqual(result["queued"], 0)
        self.assertEqual(result["imports"], [{"day": "2026-12-21", "completed": 1, "incomingRecords": 17,
            "incomingSleep": 2, "sleepSaved": 1, "dropped": 3, "validationFailures": 1, "importFailures": 1}])
        self.assertEqual(result["deviceOutcomes"][0]["metric"], "restingHeartRate")
        self.assertEqual(result["deviceOutcomes"][0]["records"], 0)
        self.assertTrue(result["deviceOutcomes"][0]["success"])
        self.assertEqual(result["rawStorage"], "disabled")


if __name__ == "__main__":
    unittest.main()
