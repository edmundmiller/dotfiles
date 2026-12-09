import pathlib
import tomllib
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config" / "codex" / "config.toml"
AGENTS = ROOT / "config" / "codex" / "agents"
MODULE = ROOT / "modules" / "agents" / "codex" / "default.nix"


class CodexModelConfigTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = tomllib.loads(CONFIG.read_text())

    def test_runtime_guidance_remains_top_level(self):
        self.assertTrue(self.config["developer_instructions"])

    def test_no_predefined_subagent_profiles(self):
        self.assertFalse(AGENTS.exists())
        self.assertNotIn(".codex/agents/", MODULE.read_text(encoding="utf-8"))
        self.assertNotIn("default_subagent_model", self.config["agents"])


if __name__ == "__main__":
    unittest.main()
