import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "config/macos"))
import indexing


class SpotlightTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.paths = [str(root / name) for name in ("A project", "B")]
        for path in self.paths:
            Path(path).mkdir()
        manifest = root / "manifest.json"
        manifest.write_text(json.dumps({"spotlight": self.paths, "timeMachine": []}))
        self.argv = ["macos-dev-exclusions", str(manifest)]
        self.enterContext(patch.object(sys, "platform", "darwin"))
        self.enterContext(patch.object(sys, "argv", self.argv))
        self.output = self.enterContext(patch.object(sys, "stdout", io.StringIO()))
        self.query = self.enterContext(patch.object(subprocess, "check_output"))
        self.md = Mock()
        self.md._MDSetExclusion.return_value = 0
        self.cf = Mock()
        self.enterContext(patch.object(indexing.c, "CDLL", side_effect=[self.cf, self.md]))

    def test_transient_null_then_valid_list_needs_no_writes(self):
        def copy_string(path, buf, size, encoding):
            buf.value = path.encode()
            return True

        self.md._MDCopyExclusionList.side_effect = [None, self.paths]
        self.cf.CFGetTypeID.side_effect = type
        self.cf.CFArrayGetTypeID.return_value = list
        self.cf.CFStringGetTypeID.return_value = str
        self.cf.CFArrayGetCount.side_effect = len
        self.cf.CFArrayGetValueAtIndex.side_effect = list.__getitem__
        self.cf.CFStringGetLength.side_effect = len
        self.cf.CFStringGetCString.side_effect = copy_string
        with patch.object(indexing.time, "sleep"):
            indexing.main()
        self.cf.CFRelease.assert_called_once_with(self.paths)
        self.md._MDSetExclusion.assert_not_called()
        self.query.assert_not_called()

    def test_check_reports_all_counts_even_after_a_match(self):
        self.argv.append("--check")
        self.query.side_effect = ["17\n", "0\n"]
        with patch.object(indexing.Spotlight, "exclusions", return_value=set(self.paths)):
            with self.assertRaisesRegex(RuntimeError, "de-indexing"):
                indexing.main()
        self.md._MDSetExclusion.assert_not_called()
        self.assertEqual(self.query.call_args_list, [
            call(["/usr/bin/mdfind", "-count", "-onlyin", path,
                  'kMDItemContentTypeTree == "public.item"'], text=True, timeout=15)
            for path in self.paths
        ])
        for path, count in zip(self.paths, (17, 0)):
            self.assertIn(f"{path} (still indexed: {count})", self.output.getvalue())

    def test_backup_only_writes_missing_exclusions_and_checks_readback(self):
        Path(self.argv[1]).write_text(json.dumps({"spotlight": [], "timeMachine": self.paths}))
        self.query.side_effect = ["  [Excluded] A project\n", "[Included] B\n", "[Included] B\n"]
        with patch.object(subprocess, "run") as write:
            with self.assertRaisesRegex(RuntimeError, "Time Machine exclusion missing"):
                indexing.main()
        write.assert_called_once_with(["/usr/bin/tmutil", "addexclusion", self.paths[1]], check=True)
        self.assertEqual([args.args[0][-1] for args in self.query.call_args_list], self.paths + self.paths[1:])

    def test_failed_queries_are_not_zero(self):
        self.argv.append("--check")
        self.query.side_effect = ["", subprocess.TimeoutExpired("mdfind", 15)]
        with patch.object(indexing.Spotlight, "exclusions", return_value=set(self.paths)):
            with self.assertRaises(RuntimeError) as failure:
                indexing.main()
        for path in self.paths:
            self.assertIn(path, str(failure.exception))

    def test_spotlight_can_return_the_same_directory_with_different_case(self):
        listed = {self.paths[0].lower(), self.paths[1]}
        indexing.c.CDLL.side_effect = [self.cf, self.md] * 2
        # Simulate case-insensitive lookup on a Linux test host.
        with patch.object(indexing.Spotlight, "exclusions", side_effect=[{self.paths[1]}, listed, listed]), \
             patch.object(indexing.os.path, "samefile", return_value=True):
            indexing.main()
            self.argv.append("--check")
            self.query.return_value = "0\n"
            indexing.main()
        self.md._MDSetExclusion.assert_called_once()
        self.assertEqual(self.query.call_count, 2)

    def test_different_directory_with_matching_casefold_is_not_excluded(self):
        self.argv.append("--check")
        with patch.object(indexing.Spotlight, "exclusions", return_value={self.paths[0].lower(), self.paths[1]}), \
             patch.object(indexing.os.path, "samefile", return_value=False):
            self.query.return_value = "0\n"
            with self.assertRaisesRegex(RuntimeError, "Spotlight exclusion missing"):
                indexing.main()

    def test_lost_privacy_entry_stops_further_writes(self):
        with patch.object(indexing.Spotlight, "exclusions", side_effect=[{"/private"}, {self.paths[0]}]):
            with self.assertRaisesRegex(RuntimeError, "/private"):
                indexing.main()
        self.md._MDSetExclusion.assert_called_once()
        self.query.assert_not_called()

    def test_null_reads_are_bounded_and_never_treated_as_empty(self):
        self.md._MDCopyExclusionList.return_value = None
        with patch.object(indexing.time, "sleep"), self.assertRaisesRegex(RuntimeError, "no exclusion list"):
            indexing.main()
        self.assertEqual(self.md._MDCopyExclusionList.call_count, 3)
        self.md._MDSetExclusion.assert_not_called()


if __name__ == "__main__":
    unittest.main()
