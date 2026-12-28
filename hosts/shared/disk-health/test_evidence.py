import json
import subprocess
import unittest
from unittest.mock import patch

import evidence


class DiskEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.outputs = {
            "lsblk": '{"blockdevices":[{"type":"disk","serial":" ABC "},'
            '{"type":"loop","serial":"ignore"},{"type":"disk","serial":null}]}',
            "systemctl": "active",
            "kernel": "nvme nvme0: 8/0/0 default/read/poll queues",
            "smartd": "",
            "findmnt /": "btrfs",
            "device /": "[/dev/nvme0n1p2].write_io_errs    0",
            "scrub /": "Status:           finished\nError summary:    no errors found",
            "findmnt /srv/production": "btrfs",
            "device /srv/production": "[/dev/nvme0n1].read_io_errs  0",
            "scrub /srv/production": "Status: finished\nError summary: no errors found",
        }

    def run_command(self, args, **kwargs):
        self.assertGreater(kwargs["timeout"], 0)
        key = args[0]
        if key == "journalctl":
            if "json" in args:
                return subprocess.CompletedProcess(args, 0, '{"__REALTIME_TIMESTAMP":"1700000000999000"}', "")
            key = "kernel" if "_TRANSPORT=kernel" in args else "smartd"
        elif key == "findmnt":
            key += " " + args[args.index("-M") + 1]
        elif key == "btrfs":
            key = args[1] + " " + args[-1]
        self.assertIn(key, self.outputs)
        value = self.outputs[key]
        if isinstance(value, Exception):
            raise value
        code, output = value if isinstance(value, tuple) else (0, value)
        return subprocess.CompletedProcess(args, code, output, "secret stderr")

    def collect(self, host):
        with patch("socket.gethostname", return_value=host), patch("subprocess.run", self.run_command):
            return evidence.collect_evidence()

    def test_healthy_spares_check_installed_filesystems_and_report_physical_serials(self):
        self.outputs.update(
            {
                "findmnt /var/lib/amp-orbs": "btrfs",
                "device /var/lib/amp-orbs": "[/dev/nvme0n1p1].write_io_errs  0",
                "scrub /var/lib/amp-orbs": "Status: finished\nError summary: no errors found",
            }
        )
        for host, collector, mount in (
            ("nuc-home", "nuc-spare-1", "/srv/production"),
            ("nuc-compute", "nuc-spare-2", "/var/lib/amp-orbs"),
        ):
            with patch.dict("os.environ", DISK_COLLECTOR_ID=collector):
                report = self.collect(host)
            self.assertEqual(report["host"], collector)
            self.assertEqual(report["issues"], [])
            self.assertEqual(report["serials"], ["ABC"])
            self.assertEqual(list(report["filesystems"]), ["/", mount])
            self.assertTrue(report["filesystems"]["/"]["scrub"]["error_free"])

    def test_unas_missing_mount_does_not_recheck_parent(self):
        self.outputs.update(
            {
                "findmnt /data": (1, ""),
                "findmnt /preservation": "btrfs",
                "device /preservation": "[/dev/sda].corruption_errs  3",
                "scrub /preservation": "Status: finished\nError summary: csum=3",
            }
        )
        report = self.collect("unas")
        self.assertEqual(report["last_backup_job_success"]["btrbk-unas"], 1700000000)
        issues = "\n".join(report["issues"])
        self.assertRegex(issues, r"/data: .*missing")
        self.assertIn("/dev/sda: corruption_errs=3", issues)
        self.assertIn("/preservation scrub", issues)

    def test_online_zpool_with_checksum_and_scan_errors(self):
        self.outputs["findmnt /"] = "zfs"
        self.outputs["zpool"] = json.dumps(
            {
                "pools": {
                    "zroot": {
                        "state": "ONLINE",
                        "error_count": "0",
                        "scan_stats": {"function": "SCRUB", "state": "FINISHED", "errors": "2"},
                        "vdevs": {
                            "disk1": {
                                "state": "ONLINE",
                                "read_errors": "0",
                                "write_errors": "0",
                                "checksum_errors": "4",
                            }
                        },
                    }
                }
            }
        )
        report = self.collect("nuc")
        self.assertIn("zroot disk1: ONLINE, 4 device errors", report["issues"])
        self.assertIn("zroot scan: FINISHED, 2 errors", report["issues"])

    def test_failures_do_not_leak_logs_or_hide_other_probes(self):
        self.outputs.update(
            {
                "systemctl": (3, "inactive"),
                "kernel": "network timeout\nI/O error, dev sda secret\nnvme nvme0: I/O timeout\nsd 7:0:0:0: attempting task abort!",
                "smartd": "secret warning",
                "device /": subprocess.TimeoutExpired("secret", 10),
                "scrub /": (1, "secret"),
            }
        )
        report = self.collect("nuc-home")
        self.assertNotIn("secret", json.dumps(report))
        self.assertEqual(report["kernel_disk_errors"], 3)
        issues = "\n".join(report["issues"])
        for expected in ("inactive", "kernel", "warnings", "TimeoutExpired", "exited 1"):
            self.assertIn(expected, issues)


if __name__ == "__main__":
    unittest.main()
