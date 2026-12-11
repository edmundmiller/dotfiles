"""Rules that used to live as AGENTS.md prose, now checked instead of read.

Each test names the guide that carried the rule. When a test here fails, fix
the source; do not restore the prose.
"""

import json
import re
import tomllib
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

# Always-loaded and scoped instruction budgets. Text that can be a check
# belongs in a check; these caps stop guides from regrowing inventories.
ROOT_AGENTS_MAX_BYTES = 6000
SCOPED_AGENTS_MAX_BYTES = 3500


def tracked_agents_md():
    for path in ROOT.rglob("AGENTS.md"):
        parts = set(path.relative_to(ROOT).parts)
        if parts & {".git", "node_modules", ".direnv", "result"}:
            continue
        yield path


class InstructionBudgetTests(unittest.TestCase):
    def test_root_agents_md_stays_within_budget(self):
        size = len((ROOT / "AGENTS.md").read_bytes())
        self.assertLessEqual(
            size,
            ROOT_AGENTS_MAX_BYTES,
            "Root AGENTS.md is loaded into every session. Move enforceable "
            "rules into tests/lints and inventories into code, not prose.",
        )

    def test_scoped_agents_md_stay_within_budget(self):
        over = [
            f"{p.relative_to(ROOT)}: {len(p.read_bytes())}"
            for p in tracked_agents_md()
            if p != ROOT / "AGENTS.md" and len(p.read_bytes()) > SCOPED_AGENTS_MAX_BYTES
        ]
        self.assertEqual([], over)


class ClaudeTemplateTests(unittest.TestCase):
    """Formerly modules/agents/claude/AGENTS.md prose."""

    settings = json.loads((ROOT / "config/claude/settings.json").read_text())

    def test_retired_plugins_stay_removed(self):
        text = json.dumps(
            [self.settings.get("enabledPlugins"), self.settings.get("extraKnownMarketplaces")]
        ).lower()
        for retired in ("duckdb", "plannotator", "wakatime"):
            self.assertNotIn(retired, text)

    def test_runtime_hooks_are_not_in_the_template(self):
        # Herdr and other runtime hooks live in the writable settings file.
        self.assertNotIn("herdr", json.dumps(self.settings.get("hooks", {})).lower())

    def test_no_predefined_subagents(self):
        self.assertFalse((ROOT / "config/claude/agents").exists())


class CodexConfigTests(unittest.TestCase):
    """Formerly modules/agents/codex/AGENTS.md prose."""

    def configs(self):
        yield ROOT / "config/codex/config.toml"
        yield from ROOT.glob("**/.codex/config.toml")

    def test_no_predefined_subagent_profiles(self):
        config = tomllib.loads((ROOT / "config/codex/config.toml").read_text())
        profiles = [k for k, v in config.get("agents", {}).items() if isinstance(v, dict)]
        self.assertEqual([], profiles)
        self.assertFalse((ROOT / "config/codex/agents").exists())

    def test_permission_profiles_do_not_mix_with_legacy_sandbox_mode(self):
        for path in self.configs():
            config = tomllib.loads(path.read_text())
            with self.subTest(path=str(path.relative_to(ROOT))):
                self.assertFalse(
                    "sandbox_mode" in config and "default_permissions" in config,
                    "legacy sandbox_mode cannot coexist with default_permissions",
                )


class CallstackDiffPackageTests(unittest.TestCase):
    """Formerly packages/callstack-diff/AGENTS.md prose."""

    package = json.loads((ROOT / "packages/callstack-diff/package.json").read_text())

    def test_types_bun_is_pinned_exactly(self):
        version = self.package["devDependencies"]["@types/bun"]
        self.assertRegex(version, r"^\d+\.\d+\.\d+$")

    def test_dev_tools_are_not_production_dependencies(self):
        runtime = set(self.package.get("dependencies", {}))
        dev_only = re.compile(r"^(vite|vitest.*|oxlint.*|@effect/tsgo|@types/.*)$")
        self.assertEqual([], sorted(d for d in runtime if dev_only.match(d)))


class SkillsCatalogTests(unittest.TestCase):
    """Formerly skills/AGENTS.md prose: generated skilld cache links stay out."""

    def test_catalog_has_no_links_outside_the_repository(self):
        escaping = []
        for path in (ROOT / "skills/catalog").rglob("*"):
            if path.is_symlink():
                target = (path.parent / path.readlink()).resolve()
                if not target.is_relative_to(ROOT):
                    escaping.append(str(path.relative_to(ROOT)))
        self.assertEqual([], escaping)


class ServiceExposureTests(unittest.TestCase):
    """Formerly modules/services/AGENTS.md prose: svc HTTPS uses the overlay."""

    # Generic public reverse proxy; no tailnet service enables it.
    ALLOWED = {"modules/services/nginx.nix"}

    def test_no_module_opens_443_outside_tailscale0(self):
        offenders = []
        pattern = re.compile(r"allowedTCPPorts[^;]*\b443\b", re.S)
        for path in [*ROOT.glob("modules/**/*.nix"), *ROOT.glob("hosts/**/*.nix")]:
            text = path.read_text(errors="ignore")
            for match in pattern.finditer(text):
                if "tailscale0" not in text[max(0, match.start() - 80) : match.start()]:
                    offenders.append(str(path.relative_to(ROOT)))
        self.assertEqual([], sorted(set(offenders) - self.ALLOWED))


class SleepDomainVocabularyTests(unittest.TestCase):
    """Formerly hass/_domains/sleep/AGENTS.md prose: retired aliases stay retired."""

    def test_retired_aliases_are_not_entities_or_aliases(self):
        offenders = []
        for path in ROOT.glob("modules/services/hass/_domains/**/*.nix"):
            for n, line in enumerate(path.read_text().splitlines(), 1):
                if line.lstrip().startswith("#"):
                    continue
                if re.search(r"ignite|launch[_ ]sequence", line, re.I):
                    offenders.append(f"{path.relative_to(ROOT)}:{n}")
        self.assertEqual([], offenders)


if __name__ == "__main__":
    unittest.main()