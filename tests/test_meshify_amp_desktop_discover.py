import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "hosts/meshify/omarchy/local/bin/amp-desktop-discover"
)


class AmpDesktopDiscoveryTest(unittest.TestCase):
    def test_registers_new_checkouts_without_changing_existing_registrations(self):
        with tempfile.TemporaryDirectory() as tempdir:
            home = Path(tempdir)
            settings = home / ".config/amp-desktop/runner.json"
            settings.parent.mkdir(parents=True)
            settings.write_text(json.dumps({"enabled": True, "runnerID": "test-app"}))
            state = home / "registered.json"
            existing = home / "manual-folder"
            existing.mkdir()
            state.write_text(json.dumps([str(existing)]))
            bin_dir = home / "bin"
            bin_dir.mkdir()
            amp = bin_dir / "amp"
            amp.write_text(
                "#!/usr/bin/env python3\n"
                "import json, os, sys\n"
                "from pathlib import Path\n"
                "state = Path(os.environ['HOME']) / 'registered.json'\n"
                "paths = json.loads(state.read_text())\n"
                "if sys.argv[1:] == ['runner', 'list', '--json']:\n"
                "    print(json.dumps({'runners': [{'runnerId': 'test-app',\n"
                "        'directories': [{'path': p} for p in paths]}]}))\n"
                "else:\n"
                "    assert sys.argv[1:6] == ['runner', 'dirs', 'add', '--runner-id', 'test-app']\n"
                "    state.write_text(json.dumps(paths + sys.argv[6:]))\n"
            )
            amp.chmod(0o755)
            env = os.environ | {
                "HOME": str(home),
                "PATH": f"{bin_dir}:{os.environ['PATH']}",
            }

            def run():
                subprocess.run(["python3", str(SCRIPT)], env=env, check=True)

            def repo(relative):
                path = home / "src" / relative
                path.mkdir(parents=True)
                subprocess.run(["git", "init", "-q", str(path)], check=True)
                return path

            direct = repo("direct")
            nested = repo("org/repo with spaces")
            for ignored in (".hidden/repo", "node_modules/repo", "org/team/too-deep"):
                repo(ignored)
            invalid = home / "src/incomplete/.git"
            invalid.mkdir(parents=True)
            (home / "src/linked").symlink_to(nested, target_is_directory=True)
            run()
            self.assertEqual(
                set(json.loads(state.read_text())),
                {str(existing), str(direct), str(nested)},
            )
            later = repo("org/cloned-later")
            worktree = home / "src/org/linked-worktree"
            subprocess.run(
                [
                    "git",
                    "-C",
                    str(direct),
                    "worktree",
                    "add",
                    "--orphan",
                    "-b",
                    "new-work",
                    str(worktree),
                ],
                check=True,
                capture_output=True,
            )
            run()
            run()
            self.assertEqual(
                set(json.loads(state.read_text())),
                {str(existing), str(direct), str(nested), str(later), str(worktree)},
            )
            settings.write_text(json.dumps({"enabled": False, "runnerID": "test-app"}))
            repo("disabled")
            run()
            self.assertEqual(len(json.loads(state.read_text())), 5)


if __name__ == "__main__":
    unittest.main()
