import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(os.environ.get("LOADWATCH_SCRIPT", Path(__file__).resolve().parents[1] / "bin/loadwatch"))

# Shaped like `pmset -g log`: a decoy "Wake Lock" line must not count as a wake.
PMSET_LOG = """\
2026-12-21 07:40:00 -0600 Sleep               \tEntering Sleep
2026-12-21 07:46:35 -0600 Wake                \tWake from Hibernate
2026-12-21 07:47:00 -0600 Assertions          \tWake Lock released
"""

TOP_OUTPUT = """\
Processes: 1 total
CPU usage: 1.0% user, 1.0% sys, 98.0% idle
COMMAND CPU
Processes: 1 total
CPU usage: 2.0% user, 3.0% sys, 95.0% idle
COMMAND CPU
busyd 42.5
other 7.0
"""


def write_executable(path, body):
    path.write_text(body)
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


class LoadwatchTest(unittest.TestCase):
    def run_samples(self, samples, sleep_gap):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        stubs = tmp / "stubs"
        stubs.mkdir()
        calls = tmp / "pmset-calls"
        (tmp / "pmset.log").write_text(PMSET_LOG)
        write_executable(stubs / "pmset", f'#!/bin/sh\necho call >> "{calls}"\ncat "{tmp}/pmset.log"\n')
        (tmp / "top.out").write_text(TOP_OUTPUT)
        write_executable(stubs / "top", f'#!/bin/sh\ncat "{tmp}/top.out"\n')
        env = {
            **os.environ,
            "HOME": str(tmp),
            "PATH": f"{stubs}:/usr/bin:/bin:/usr/sbin:/sbin",
            "LOADWATCH_TOP_BIN": str(stubs / "top"),
            "LOADWATCH_INTERVAL": "0",
            "LOADWATCH_SLEEP_GAP": str(sleep_gap),
            "LOADWATCH_SAMPLES": str(samples),
        }
        subprocess.run(["/bin/bash", str(SCRIPT)], env=env, check=True, timeout=30)
        rows = (tmp / ".local/state/loadwatch/samples.csv").read_text().splitlines()
        return rows, len(calls.read_text().splitlines()) if calls.exists() else 0

    def test_power_log_is_read_once_while_awake(self):
        rows, pmset_calls = self.run_samples(samples=4, sleep_gap=90)
        self.assertEqual(pmset_calls, 1)
        self.assertEqual(len(rows), 5)  # header + one row per sample

    def test_sleep_gap_rereads_the_power_log(self):
        # With no tolerated gap, every pause between samples looks like sleep.
        _, pmset_calls = self.run_samples(samples=3, sleep_gap=-1)
        self.assertEqual(pmset_calls, 3)

    def test_rows_keep_wake_kind_and_top_process(self):
        rows, _ = self.run_samples(samples=2, sleep_gap=90)
        for row in rows[1:]:
            cols = row.split(",")
            self.assertEqual(len(cols), 12)
            self.assertEqual(cols[3:6], ["95.0", "busyd", "42.5"])
            self.assertEqual(cols[9], "Wake")
            self.assertGreater(int(cols[8]), 0)


if __name__ == "__main__":
    unittest.main()
