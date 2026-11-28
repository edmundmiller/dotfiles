import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
CHECKER = ROOT / "scripts/check_jscpd.py"


class JscpdTests(unittest.TestCase):
    def test_scans_only_tracked_working_files_and_preserves_detector_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            (root / ".git/info/exclude").write_text("/.amp/in/\n/local-only/\n")
            (root / ".gitignore").write_text("ignored/\n")
            config = {
                "gitignore": True,
                "threshold": 10,
                "minTokens": 50,
                "ignore": ["**/vendor/**"],
                "output": ".jscpd-report",
            }
            (root / ".jscpd.json").write_text(json.dumps(config))
            for name in (
                "source.js", ".amp/tracked.js", "ignored/tracked.js",
                "space and\nnewline.js", "deleted.js",
            ):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("original tracked content")
            (root / "linked.js").symlink_to("source.js")
            subprocess.run(["git", "add", "--force", "."], cwd=root, check=True)
            (root / "source.js").write_text("current working content")
            (root / "deleted.js").unlink()
            for name in (".amp/in/worktree/copy.js", ".amp/other.js", "local-only/copy.js", "untracked.js"):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("must not be scanned")

            # Replace only the external detector. Observe the actual files it
            # receives, not calls to the snapshot implementation's helpers.
            tools = root / "tools"
            tools.mkdir()
            detector = tools / "npx"
            detector.write_text(
                f"#!{sys.executable}\n"
                "import json, os, pathlib, sys\n"
                "root = pathlib.Path.cwd()\n"
                "config = json.loads((root / '.jscpd.json').read_text())\n"
                "report = pathlib.Path(config['output'])\n"
                "report.mkdir(parents=True, exist_ok=True)\n"
                "(report / 'inputs.json').write_text(json.dumps({\n"
                "  'files': {str(p): p.read_text() for p in root.rglob('*.js')},\n"
                "  'config': config, 'snapshot': str(root),\n"
                "  'cutoff': os.environ.get('NPM_CONFIG_BEFORE'),\n"
                "}))\n"
                "sys.exit(7)\n"
            )
            detector.chmod(0o755)
            result = subprocess.run(
                [sys.executable, str(CHECKER)], cwd=root,
                env={**os.environ, "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}", "NPM_CONFIG_BEFORE": "2000-01-01"},
                text=True, capture_output=True,
            )
            self.assertEqual(result.returncode, 7, result.stdout + result.stderr)
            report = json.loads((root / ".jscpd-report/inputs.json").read_text())
            snapshot = Path(report["snapshot"])
            files = {str(Path(name).relative_to(snapshot)): value for name, value in report["files"].items()}
            self.assertEqual(files, {
                "source.js": "current working content",
                ".amp/tracked.js": "original tracked content",
                "ignored/tracked.js": "original tracked content",
                "space and\nnewline.js": "original tracked content",
            })
            self.assertEqual(report["config"], {
                **config, "gitignore": False, "output": str(root / ".jscpd-report"),
            })
            self.assertIsNone(report["cutoff"])
            self.assertFalse(snapshot.exists(), "temporary scan files must be removed even on failure")


if __name__ == "__main__":
    unittest.main()
