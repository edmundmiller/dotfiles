import json
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
OMARCHY = REPO_ROOT / "hosts" / "meshify" / "omarchy"
LOCK_ID = "io.github.sirjul1337.lock-explorer"


class LockPolicyTest(unittest.TestCase):
    def test_unlock_prompt_stays_awake_for_thirty_seconds(self) -> None:
        shell_config = json.loads(
            (OMARCHY / "config" / "omarchy" / "shell.json").read_text()
        )
        lock = next(entry for entry in shell_config["plugins"] if entry["id"] == LOCK_ID)

        self.assertEqual(lock["blankMs"], 30000)
        self.assertEqual(lock["wakeGraceMs"], 1000)
        self.assertEqual(lock["design"], "classic")
        self.assertEqual(lock["unlock"], "none")
        self.assertEqual(lock["reduceMotion"], "on")

    def test_pinned_lock_replaces_both_previous_lock_services(self) -> None:
        plugins = json.loads((OMARCHY / "plugins.lock.json").read_text())["plugins"]
        lock = next(entry for entry in plugins if entry["id"] == LOCK_ID)
        shell_config = json.loads(
            (OMARCHY / "config" / "omarchy" / "shell.json").read_text()
        )
        recovery_manifest = json.loads((OMARCHY / "manifest.json").read_text())
        file_targets = {entry["target"] for entry in recovery_manifest["files"]}

        self.assertTrue(lock["enabled"])
        self.assertRegex(lock["revision"], r"^[0-9a-f]{40}$")
        self.assertTrue(
            {"omarchy.lock", "edmundmiller.lock"}.issubset(
                shell_config["disabledPlugins"]
            )
        )
        self.assertNotIn(
            "edmundmiller.lock", {entry["id"] for entry in shell_config["plugins"]}
        )
        self.assertFalse(
            any("plugins/edmundmiller.lock/" in target for target in file_targets)
        )


if __name__ == "__main__":
    unittest.main()
