import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


@unittest.skipUnless(sys.platform == "linux", "Meshify uses Linux directory exchange")
class OmamailUpdateTest(unittest.TestCase):
    def test_upgrade_noop_conflict_and_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            upstream = home / "upstream"
            upstream.mkdir()
            app = home / ".local/share/omamail/Omamail"
            app.mkdir(parents=True)
            tools = home / ".cache/omamail-jev-build/nsh/bin"
            tools.mkdir(parents=True)
            script = home / "setup-omamail-jev"
            shutil.copy2(
                Path(__file__).resolve().parents[1]
                / "hosts/meshify/omarchy"
                / script.name,
                script,
            )
            env = {"HOME": tmp, "PATH": f"{tools}:{os.environ['PATH']}"}

            def git(*args):
                return subprocess.check_output(
                    ["git", *args], cwd=upstream, env=env, text=True
                ).strip()

            def tool(name, body):
                path = tools / name
                path.write_text("#!/bin/sh\nset -eu\n" + body)
                path.chmod(0o755)

            def release(version, content):
                (upstream / "nsh.json").write_text(json.dumps({"version": version}))
                (upstream / "app").write_text(content + "\n")
                git("add", ".")
                git("commit", "-qm", version)
                git("tag", "v" + version)
                data = {"draft": False, "prerelease": False, "tag_name": f"v{version}"}
                tool("curl", f"echo '{json.dumps(data)}'")

            git("init", "-q")
            git("config", "user.name", "Test")
            git("config", "user.email", "test@example.com")
            git(
                "config",
                "--global",
                f"url.{upstream}.insteadOf",
                "https://github.com/huacnlee/omamail.git",
            )
            release("0.15.2", "stock")
            (app / "Omamail").write_text("original")
            (app / "Omamail").chmod(0o755)
            shutil.copytree(app, app.with_name("Omamail.before-jev"))
            marker = app / ".jev-release"
            marker.write_text(f"v0.15.2 {git('rev-parse', 'HEAD')} {'0' * 64}\n")
            (home / "patches").mkdir()
            (home / "patches/omamail-jev.patch").write_text(
                "--- a/app\n+++ b/app\n@@ -1 +1 @@\n-stock\n+focused\n"
            )
            for name in ("node", "bwrap", "cargo"):
                tool(name, "exit 0")
            tool(
                "nsh",
                """
                test "$1" = package || exit 0
                mkdir -p .nsh/out/Omamail/nsh
                install -m755 app .nsh/out/Omamail/Omamail
                jq -r .version nsh.json >> .nsh/out/Omamail/Omamail
                cp app .nsh/out/Omamail/nsh/bundle.nshc
            """,
            )
            release("0.15.3", "stock")
            subprocess.run([script, "update"], env=env, check=True)
            self.assertEqual((app / "Omamail").read_text(), "focused\n0.15.3\n")
            inode = app.stat().st_ino
            subprocess.run([script, "update"], env=env, check=True)
            self.assertEqual(app.stat().st_ino, inode)
            release("0.15.4", "incompatible")
            failed = subprocess.run(
                [script, "update"], env=env, capture_output=True, check=False
            )
            self.assertNotEqual(failed.returncode, 0)
            self.assertEqual(app.stat().st_ino, inode)
            subprocess.run([script, "rollback"], env=env, check=True)
            self.assertEqual((app / "Omamail").read_text(), "original")
            tool("curl", 'touch "$HOME/checked"; exit 1')
            subprocess.run([script, "update"], env=env, check=True)
            self.assertFalse((home / "checked").exists())
            self.assertEqual((app / "Omamail").read_text(), "original")
            marker.write_text(f"v0.15.4 {git('rev-parse', 'HEAD')} incomplete\n")
            failed = subprocess.run(
                [script, "update"], env=env, capture_output=True, check=False
            )
            self.assertNotEqual(failed.returncode, 0)
            self.assertFalse((home / "checked").exists())


if __name__ == "__main__":
    unittest.main()
