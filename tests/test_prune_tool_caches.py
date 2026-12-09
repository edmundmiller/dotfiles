"""Weekly tool-cache prune runs each installed tool and survives failures."""

from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "config/mole/prune-tool-caches.sh"


class PruneToolCachesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.bin = Path(temp.name) / "bin"
        self.bin.mkdir()
        self.calls = Path(temp.name) / "calls"
        self.home = Path(temp.name) / "home"
        self.bun_cache = self.home / ".bun/install/cache"
        self.bun_cache.mkdir(parents=True)

    def fake(self, name: str, code: int = 0) -> None:
        tool = self.bin / name
        tool.write_text(f'#!/bin/sh\necho "{name} $*" >> "{self.calls}"\nexit {code}\n')
        tool.chmod(0o755)

    def run_prune(self, dry: bool = False) -> str:
        env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.home), "CACHE_PRUNE_DRY_RUN": "1" if dry else "0"}
        return subprocess.run(["/bin/bash", str(SCRIPT)], env=env, check=True, capture_output=True, text=True).stdout

    def recorded(self) -> list[str]:
        return self.calls.read_text().splitlines() if self.calls.exists() else []

    def test_dry_run_changes_nothing(self):
        self.fake("uv")
        self.fake("docker")
        out = self.run_prune(dry=True)
        self.assertIn("would run uv cache prune", out)
        # Only the read-only daemon probe may run.
        self.assertEqual(self.recorded(), ["docker info"])
        self.assertTrue(self.bun_cache.exists())

    def test_failure_does_not_stop_later_steps(self):
        self.fake("uv", code=2)
        self.fake("brew")
        self.fake("docker")
        out = self.run_prune()
        self.assertIn("failed uv cache prune --force (exit 2)", out)
        self.assertIn("brew cleanup --prune=30", self.recorded())
        self.assertIn("docker image prune --all --force --filter until=720h", self.recorded())
        self.assertFalse(self.bun_cache.exists())
        self.assertIn("cache prune: 4 ran, 1 failed", out)

    def test_skips_docker_when_daemon_is_down(self):
        self.fake("docker", code=1)
        self.run_prune()
        self.assertEqual(self.recorded(), ["docker info"])


if __name__ == "__main__":
    unittest.main()
