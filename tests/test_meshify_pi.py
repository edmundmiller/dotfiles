import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SETUP = ROOT / "hosts/meshify/omarchy/setup-pi"


@unittest.skipUnless(shutil.which("uv"), "requires uv for setup-pi")
class MeshifyPiTest(unittest.TestCase):
    def test_migrate_once_and_repeat_without_local_bin_on_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            tools = home / "bin"
            tools.mkdir()
            for name, body in {
                "git": "mkdir -p .git",
                "node": "mkdir out",
                "npm": 'mkdir -p "$3/node_modules/.bin"; ln -sf /bin/true "$3/node_modules/.bin/qmd"',
            }.items():
                tool = tools / name
                tool.write_text(f"#!/bin/sh\nset -e\n{body}\n")
                tool.chmod(0o755)
            env = dict(os.environ, HOME=tmp, PATH=f"{tools}:/usr/bin:/bin")
            env.pop("PI_CODING_AGENT_DIR", None)
            env.setdefault("UV_CACHE_DIR", str(Path.home() / ".cache/uv"))
            settings = home / ".pi/agent/settings.json"
            settings.parent.mkdir(parents=True)
            retired = {
                "source": "git:https://gist.github.com/30c35e985b5ca59f8e6f69a66520d487.git",
                "extensions": ["edit.ts"],
                "skills": [],
            }
            extra = {"source": "npm:my-plugin", "skills": []}
            legacy = [
                retired,
                "npm:pi-tool-display",
                "npm:@howaboua/pi-cache-hit-predictor@0.0.1",
                "npm:@howaboua/pi-observatory@0.0.6",
                {"source": "npm:pi-intercom@0.18.1", "skills": []},
                {
                    "source": "git:github.com/offline-ant/pi-semaphore",
                    "extensions": ["extensions/semaphore-locks.ts"],
                    "skills": [],
                },
            ]
            settings.write_text(json.dumps({"packages": [*legacy, extra]}))

            def restore():
                uv = shutil.which("uv", path=env["PATH"]) or shutil.which("uv")
                subprocess.run(
                    [uv, "run", "--script", SETUP], env=env, check=True, timeout=30
                )
                return json.loads(settings.read_text())

            first = restore()
            self.assertIn("-extensions/session-highlights.ts", first["extensions"])
            for package in legacy:
                self.assertNotIn(package, first["packages"])
            self.assertIn(extra, first["packages"])
            self.assertTrue((home / ".local/bin/qmd").is_file())
            self.assertEqual(restore(), first)
            first["packages"].append("npm:pi-tool-display")
            settings.write_text(json.dumps(first))
            self.assertEqual(restore(), first)
