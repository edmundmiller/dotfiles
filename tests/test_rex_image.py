"""Check the rex-image public command without touching a user's Rex server."""

import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "config/rex/image.sh"


class RexImageTests(unittest.TestCase):
    def test_image_path_is_data_and_split_does_not_follow_app_focus(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            image = root / "-example '$(touch INJECTED)'.svg"
            image.write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
            # A CLI stand-in exposes the requested operation without creating panes.
            rex = root / "rex"
            rex.write_text(
                "#!/usr/bin/env python3\n"
                "import json, sys\nprint(json.dumps(sys.argv[1:]))\n"
            )
            rex.chmod(0o755)
            renderer = root / "chafa"
            renderer.write_text("#!/bin/sh\nexit 0\n")
            renderer.chmod(0o755)
            env = os.environ | {
                "PATH": f"{root}:{os.environ['PATH']}",
                "REX_SESSION": "session:agent-not-viewed",
                "REX_BLOCK": "block:agent-not-focused",
                "REX_SERVER": "unix:///isolated.sock",
            }
            result = subprocess.run(
                ["bash", str(SCRIPT), image.name],
                cwd=root,
                env=env,
                text=True,
                capture_output=True,
                check=True,
            )
            args = json.loads(result.stdout)
            separator = args.index("--")
            self.assertEqual(
                args[:separator],
                [
                    "run", "--session", env["REX_SESSION"],
                    "--block", env["REX_BLOCK"], "--split=right",
                    "--focus=false", "--keep-open", "--shell=none", "--json",
                ],
            )
            self.assertEqual(
                args[separator + 1:],
                [str(renderer), "--format=kitty", "--passthrough=none",
                 "--animate=off", "--", str(image)],
            )
            self.assertFalse((root / "INJECTED").exists())

    def test_invalid_requests_fail_before_contacting_rex(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            marker = root / "called"
            rex = root / "rex"
            rex.write_text(f"#!/bin/sh\ntouch {shlex.quote(str(marker))}\n")
            rex.chmod(0o755)
            image = root / "example.png"
            image.write_bytes(b"image")
            env = os.environ | {
                "PATH": f"{root}:{os.environ['PATH']}",
                "REX_SESSION": "session:agent", "REX_BLOCK": "block:agent",
            }
            for args, missing in [
                ([], None), ([str(image), "extra"], None),
                ([str(root / "missing.png")], None), ([str(root)], None),
                ([str(image)], "REX_SESSION"), ([str(image)], "REX_BLOCK"),
            ]:
                with self.subTest(args=args, missing=missing):
                    current = env.copy()
                    if missing:
                        current.pop(missing)
                    result = subprocess.run(
                        ["bash", str(SCRIPT), *args], env=current,
                        text=True, capture_output=True, check=False,
                    )
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertTrue(result.stderr)
                    self.assertFalse(marker.exists())


if __name__ == "__main__":
    unittest.main()
