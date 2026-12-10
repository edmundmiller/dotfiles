"""Opt-in native contract test, including an indexed positive control.

Run outside a Nix build sandbox:
DOTFILES_TEST_SPOTLIGHT=1 python3 -m unittest tests.test_macos_indexing -v
"""

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "config/macos/indexing.py"
SPEC = importlib.util.spec_from_file_location("macos_indexing", SCRIPT)
INDEXING = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(INDEXING)


@unittest.skipUnless(
    sys.platform == "darwin" and os.environ.get("DOTFILES_TEST_SPOTLIGHT") == "1",
    "requires an opted-in Mac with Spotlight indexing enabled",
)
class MacOSIndexingTests(unittest.TestCase):
    def test_cli_excludes_projects_but_preserves_search_and_source_backups(self):
        with tempfile.TemporaryDirectory(prefix="dotfiles-indexing-", dir=Path.home()) as directory:
            root = Path(directory).resolve()
            project = root / "projects with spaces"
            control = root / "searchable"
            cache = root / "cache"
            missing = root / "future-root"
            for path in (project, control, cache):
                path.mkdir()
            for path in (project, control):
                (path / "indexing-control.txt").write_text("Spotlight positive control\n")
            manifest = root / "manifest.json"
            alias = root / "project-alias"
            alias.symlink_to(project, target_is_directory=True)
            manifest.write_text(json.dumps({
                "spotlight": [str(project), str(alias), str(missing)],
                "timeMachine": [str(cache)],
            }))
            api = INDEXING.Spotlight()

            def indexed(path):
                return subprocess.check_output([
                    "/usr/bin/mdfind", "-onlyin", str(path),
                    'kMDItemFSName == "indexing-control.txt"',
                ], text=True).strip() != ""

            def wait_for(predicate):
                deadline = time.monotonic() + 90
                while time.monotonic() < deadline:
                    if predicate():
                        return
                    time.sleep(1)
                self.fail("Spotlight did not reach the expected state within 90 seconds")

            def run(*args):
                return subprocess.run(
                    [sys.executable, str(SCRIPT), str(manifest), *args],
                    text=True, capture_output=True,
                )

            try:
                # A zero-result test without this control could pass with
                # indexing broken or disabled for the entire home directory.
                subprocess.run(["/usr/bin/mdimport", str(root)], check=True)
                wait_for(lambda: indexed(project) and indexed(control))
                before = run("--check")
                self.assertNotEqual(before.returncode, 0)
                self.assertIn("Spotlight exclusion missing", before.stderr)
                applied = run()
                self.assertEqual(applied.returncode, 0, applied.stderr)
                again = run()
                self.assertEqual(again.returncode, 0, again.stderr)
                wait_for(lambda: not indexed(project))
                checked = run("--check")
                self.assertEqual(checked.returncode, 0, checked.stderr)
                self.assertTrue(indexed(control))
                self.assertFalse(missing.exists())
                source_backup = subprocess.check_output(
                    ["/usr/bin/tmutil", "isexcluded", str(project)], text=True,
                    env=os.environ | {"LC_ALL": "C"},
                )
                self.assertTrue(source_backup.startswith("[Included]"), source_backup)
            finally:
                api.reconcile(project, excluded=False)
                subprocess.run(["/usr/bin/tmutil", "removeexclusion", str(cache)], check=True)
