import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


SOURCE = Path(__file__).resolve().parents[1]


class PromptSyncTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "bundle"
        shutil.copytree(SOURCE, self.root, ignore=shutil.ignore_patterns("__pycache__"))

    def run_helper(self, *args):
        return subprocess.run(
            [sys.executable, str(self.root / "scripts/sync.py"), *args],
            capture_output=True, text=True, check=False,
        )

    def export(self):
        result = self.run_helper("export-personal")
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def import_prompts(self, prompts):
        source = self.root.parent / "export.json"
        source.write_text(json.dumps(prompts), encoding="utf-8")
        return self.run_helper("import-personal", str(source))

    def test_round_trip_preserves_text_and_retains_absent_prompts(self):
        original = {p["name"]: p for p in self.export()}
        updated = {"name": "help-me-help-you", "title": "Feedback vocabulary", "body": "α\r\n\r\nKeep this trailing space. "}
        added = {"name": "another-prompt", "title": "Another prompt", "body": "First line.\n\n"}
        result = self.import_prompts([updated, added])
        self.assertEqual(result.returncode, 0, result.stderr)
        exported = {p["name"]: p for p in self.export()}
        self.assertEqual(exported, {**original, updated["name"]: updated, added["name"]: added})
        self.assertEqual((self.root / "references/help-me-help-you.txt").read_bytes(), updated["body"].encode())

    def test_export_excludes_builtins(self):
        self.assertEqual(
            {p["name"] for p in self.export()},
            {
                "help-me-help-you", "new-model-who-dis", "unstructured-text-liability",
                "draft-spec", "implement-spec", "resolve-conflicts", "test-first", "try-prototype",
            },
        )

    def test_invalid_imports_leave_every_file_unchanged(self):
        valid = {"name": "new-prompt", "title": "New prompt", "body": "Valid first entry"}
        invalid = [
            {"name": "../escape", "title": "Bad path", "body": "Invalid"},
            {"name": "ship", "title": "Ship override", "body": "Invalid"},
            {"name": "missing-body", "title": "Missing body"},
            {"name": "non-string", "title": "Non-string", "body": 4},
            valid,
        ]
        before = {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        for prompt in invalid:
            with self.subTest(prompt=prompt):
                result = self.import_prompts([valid, prompt])
                self.assertNotEqual(result.returncode, 0)
                after = {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
                self.assertEqual(after, before)


if __name__ == "__main__":
    unittest.main()
