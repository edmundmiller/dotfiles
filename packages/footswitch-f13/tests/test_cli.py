"""CLI contract tests against a simulated B001 configuration interface."""

import contextlib
import io
from pathlib import Path
import runpy
import sys
import types
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "footswitch-f13.py"


class Pedal:
    def __init__(self, current, *, persist=True):
        self.slots = {
            1: bytes.fromhex("08 01 00 29 00 00 00 00"),
            2: current,
            3: bytes.fromhex("08 01 00 28 00 00 00 00"),
        }
        self.replies = []
        self.target = None
        self.persist = persist
        self.writes = 0

    def open_path(self, path):
        if path != b"config":
            raise OSError("Not the configuration interface")

    def write(self, report):
        if len(report) != 9 or report[0] != 0:
            raise OSError("Expected report ID 0 plus an eight-byte payload")
        data = report[1:]
        if self.target is not None:
            if self.persist:
                self.slots[self.target] = data
            self.target = None
            self.writes += 1
            self.replies.append(bytes.fromhex("81 55 00 00 00 00 00 00"))
        elif data[:3] == bytes([1, 0x82, 8]):
            self.replies.append(self.slots[data[3]])
        elif data[:3] == bytes([1, 0x81, 8]):
            self.target = data[3]
        else:
            raise OSError("Unsupported command")
        return len(report)

    def read(self, size, timeout):
        return self.replies.pop(0) if self.replies else []

    def close(self):
        pass


class CliTests(unittest.TestCase):
    def invoke(self, pedal, action, *, count=1):
        def enumerate_devices(vendor, product):
            self.assertEqual((vendor, product), (0x3553, 0xB001))
            return [
                {"usage_page": 1, "usage": 6, "path": b"keyboard"},
                *[{"usage_page": 1, "usage": 0, "path": b"config"}] * count,
            ]

        backend = types.SimpleNamespace(enumerate=enumerate_devices, device=lambda: pedal)
        output = io.StringIO()
        code = 0
        with (
            patch.dict(sys.modules, hid=backend, hidraw=backend),
            patch.object(sys, "argv", [str(SCRIPT), action]),
            contextlib.redirect_stdout(output),
        ):
            try:
                runpy.run_path(str(SCRIPT), run_name="__main__")
            except SystemExit as error:
                code = error.code
        return code, output.getvalue()

    def test_apply_persists_f13_hold_and_preserves_other_slots(self):
        # F14 plus right-Alt distinguishes key, modifier, and output-mode errors.
        pedal = Pedal(bytes.fromhex("08 81 40 69 00 00 00 00"))
        code, output = self.invoke(pedal, "apply")
        self.assertEqual(code, 0)
        self.assertIn("saved and read back", output)
        self.assertEqual(pedal.slots[2], bytes.fromhex("08 01 00 68 00 00 00 00"))
        self.assertEqual(pedal.slots[1][3], 0x29)
        self.assertEqual(pedal.slots[3][3], 0x28)
        code, output = self.invoke(pedal, "apply")
        self.assertEqual(code, 0)
        self.assertIn("already configured", output)
        self.assertEqual(pedal.writes, 1)

    def test_status_never_changes_settings(self):
        pedal = Pedal(bytes.fromhex("08 01 00 05 00 00 00 00"))
        code, output = self.invoke(pedal, "status")
        self.assertEqual(code, 0)
        self.assertIn("Not configured as F13 hold", output)
        self.assertEqual(pedal.writes, 0)

    def test_failed_readback_is_not_reported_as_success(self):
        pedal = Pedal(bytes.fromhex("08 01 00 05 00 00 00 00"), persist=False)
        code, output = self.invoke(pedal, "apply")
        self.assertIn("read-back mismatch", str(code))
        self.assertNotIn("saved and read back", output)

    def test_unsupported_configuration_is_not_overwritten(self):
        pedal = Pedal(bytes.fromhex("08 04 00 05 00 00 00 00"))
        code, _ = self.invoke(pedal, "apply")
        self.assertIn("Unsupported slot-2 configuration", str(code))
        self.assertEqual(pedal.writes, 0)

    def test_missing_or_ambiguous_devices_are_not_programmed(self):
        for count in (0, 2):
            with self.subTest(count=count):
                pedal = Pedal(bytes.fromhex("08 01 00 05 00 00 00 00"))
                code, _ = self.invoke(pedal, "apply", count=count)
                self.assertIn(f"found {count}", str(code))
                self.assertEqual(pedal.writes, 0)


if __name__ == "__main__":
    unittest.main()
