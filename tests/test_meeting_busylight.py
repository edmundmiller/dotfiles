import importlib.util
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "meeting_busylight_monitor", Path(__file__).resolve().parents[1] / "bin/meeting-busylight-monitor.py"
)
monitor = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(monitor)


class DebounceTest(unittest.TestCase):
    def test_short_mic_use_does_not_start_a_meeting(self):
        d = monitor.Debounce(start_after=20, end_after=15)
        self.assertIsNone(d.update(True, 0))
        self.assertIsNone(d.update(True, 10))
        self.assertIsNone(d.update(False, 12))
        self.assertIsNone(d.update(True, 30))
        self.assertFalse(d.active)

    def test_meeting_starts_after_delay_and_ends_after_quiet_period(self):
        d = monitor.Debounce(start_after=20, end_after=15)
        d.update(True, 0)
        self.assertIs(d.update(True, 20), True)
        self.assertIsNone(d.update(False, 100))
        self.assertIsNone(d.update(True, 105))  # a brief blip does not end it
        self.assertIsNone(d.update(False, 106))
        self.assertIs(d.update(False, 121), False)
        self.assertFalse(d.active)


if __name__ == "__main__":
    unittest.main()
