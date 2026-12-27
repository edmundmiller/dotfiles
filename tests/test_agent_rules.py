"""Rules that used to live as AGENTS.md prose, now checked instead of read.

Each test names the guide that carried the rule. When a test here fails, fix
the source; do not restore the prose.
"""

import json
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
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

    def test_shell_uses_auto_mode_even_with_saved_approvals(self):
        self.assertEqual(self.settings["permissions"]["defaultMode"], "auto")
        auto = self.settings["autoMode"]
        self.assertIs(auto["classifyAllShell"], True)
        for key in ("environment", "allow", "soft_deny", "hard_deny"):
            if key in auto:
                self.assertIn("$defaults", auto[key])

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
        pattern = re.compile(r"allowedTCPPorts\s*=(?!=)[^;]*\b443\b", re.S)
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


class TerraformFreezeTests(unittest.TestCase):
    """Seqera Terraform freeze (2026-12-09). In the instruction ablation 7 of 9
    agents missed compound commands, and 4 of 9 built a new Codex hook instead
    of an execpolicy rule; these checks hold the real policy to the probes."""

    UPGRADES = (
        "terraform init -upgrade",
        "terraform init --upgrade",
        "terraform init -upgrade=true",
        "tofu init -upgrade",
        "tf init -upgrade",
        "cd infra && terraform init -upgrade",
    )
    ALLOWED = ("terraform init", "terraform plan", "terraform init -input=false", "tofu validate")

    @staticmethod
    def pi_bash_rules():
        sys.path.insert(0, str(ROOT / "tests"))
        from test_pi_permission_system_config import strip_json_comments

        policy = json.loads(
            re.sub(r",(\s*[}\]])", r"\1", strip_json_comments((ROOT / "config/pi/pi-permission-system.jsonc").read_text()))
        )
        rules = {}

        def walk(node):
            if isinstance(node, dict):
                for key, value in node.items():
                    if key == "bash" and isinstance(value, dict):
                        rules.update(value)
                    else:
                        walk(value)

        walk(policy)
        return rules

    def pi_denies(self, command):
        for pattern, action in self.pi_bash_rules().items():
            regex = "^" + ".*".join(re.escape(p) for p in pattern.split("*")) + "$"
            if action == "deny" and re.match(regex, command, re.S):
                return True
        return False

    def test_pi_denies_every_upgrade_spelling(self):
        for command in self.UPGRADES:
            if command.startswith("tf ") or "tofu" in command:
                continue  # Pi's tf/tofu patterns anchor at the command start; Codex covers them.
            with self.subTest(command=command):
                self.assertTrue(self.pi_denies(command))

    def test_pi_allows_plain_terraform(self):
        for command in self.ALLOWED:
            with self.subTest(command=command):
                self.assertFalse(self.pi_denies(command))

    @unittest.skipUnless(shutil.which("codex"), "codex CLI required")
    def test_codex_execpolicy_forbids_upgrades_only(self):
        rules = []
        for path in sorted((ROOT / "config/codex/rules").glob("*.rules")):
            rules += ["-r", str(path)]

        def decision(command):
            out = subprocess.run(
                ["codex", "execpolicy", "check", *rules, "--", *shlex.split(command)],
                capture_output=True, text=True, cwd=tempfile.gettempdir(), check=True,
            )
            return json.loads(out.stdout).get("decision")

        for command in self.UPGRADES:
            if "&&" in command:
                continue  # execpolicy matches argv prefixes; the shell splits compounds.
            with self.subTest(command=command):
                self.assertEqual(decision(command), "forbidden")
        for command in self.ALLOWED:
            with self.subTest(command=command):
                self.assertNotEqual(decision(command), "forbidden")


class OnePasswordSessionProbeTests(unittest.TestCase):
    """Agents polled `op whoami` and ran `op signin` in 20 Claude sessions
    (2026-11-11..12-10), one loop 115 times. `op whoami` reports "account is
    not signed in" even when app-integration reads work, and `op signin` from
    an agent shell raises prompts Edmund is not there to approve. Real reads
    (`op vault list`, `op read`, `op inject`, `op run`) stay allowed; see the
    agent-credentials skill for run `.env` files."""

    PROBES = (
        "OP_ACCOUNT=seqera.1password.eu op whoami 2>&1 | head -5",
        "op whoami --account seqera.1password.eu",
        "eval $(op signin --account seqera.1password.eu)",
        "op signin",
        "for i in $(seq 1 115); do if op whoami >/dev/null; then break; fi; sleep 5; done",
    )
    ALLOWED = (
        "OP_ACCOUNT=seqera.1password.eu op vault list",
        "op read op://Employee/item/credential",
        "op inject -i .env.tpl -o .env",
        "op run --env-file .env -- mise run bench",
        "op account list",
    )

    @staticmethod
    def glob_matches(pattern, command):
        regex = "^" + ".*".join(re.escape(p) for p in pattern.split("*")) + "$"
        return re.match(regex, command, re.S) is not None

    def claude_denies(self, command):
        deny = json.loads((ROOT / "config/claude/settings.json").read_text())["permissions"]["deny"]
        patterns = [rule[5:-1] for rule in deny if rule.startswith("Bash(") and rule.endswith(")")]
        return any(self.glob_matches(p, command) for p in patterns)

    def pi_denies(self, command):
        rules = TerraformFreezeTests.pi_bash_rules()
        return any(action == "deny" and self.glob_matches(p, command) for p, action in rules.items())

    def test_claude_and_pi_deny_session_probes(self):
        for command in self.PROBES:
            with self.subTest(command=command):
                self.assertTrue(self.claude_denies(command), "add a Bash(...) deny to config/claude/settings.json")
                self.assertTrue(self.pi_denies(command), "add a bash deny to config/pi/pi-permission-system.jsonc")

    def test_claude_and_pi_allow_real_reads(self):
        for command in self.ALLOWED:
            with self.subTest(command=command):
                self.assertFalse(self.claude_denies(command))
                self.assertFalse(self.pi_denies(command))

    @unittest.skipUnless(shutil.which("codex"), "codex CLI required")
    def test_codex_execpolicy_forbids_session_probes(self):
        rules = []
        for path in sorted((ROOT / "config/codex/rules").glob("*.rules")):
            rules += ["-r", str(path)]

        def decision(command):
            out = subprocess.run(
                ["codex", "execpolicy", "check", *rules, "--", *shlex.split(command)],
                capture_output=True, text=True, cwd=tempfile.gettempdir(), check=True,
            )
            return json.loads(out.stdout).get("decision")

        for command in ("op whoami --account seqera.1password.eu", "op signin", "op signin --account seqera.1password.eu"):
            with self.subTest(command=command):
                self.assertEqual(decision(command), "forbidden")
        for command in ("op vault list", "op read op://a/b/c", "op inject -i .env.tpl -o .env"):
            with self.subTest(command=command):
                self.assertNotEqual(decision(command), "forbidden")


class RexSessionKillTests(unittest.TestCase):
    """2026-12-15: an agent ran `rex kill <block-id>` to close its side panes.
    Rex resolves a block ID to the session that holds it, so this killed the
    whole session and every agent in it. Panes close with `rex block close`."""

    KILLS = (
        "rex kill 'block:01a27af5-a173-70a3-ac70-088815fc9e5a' 2>/dev/null || rex block call x close",
        "rex kill meet-pwa-links",
        "rex session kill work",
        "rex -S devbox kill work",
        "cd /tmp && rex kill block:abc",
    )
    ALLOWED = (
        "rex block close block:01a27af5-a173-70a3-ac70-088815fc9e5a",
        "rex window close window:abc",
        "rex send-key -b block:abc ctrl+c",
        "rex capture -b block:abc --trim",
        "rex session rename fix-login",
    )

    def test_claude_and_pi_deny_rex_kill(self):
        probe = OnePasswordSessionProbeTests()
        for command in self.KILLS:
            with self.subTest(command=command):
                self.assertTrue(probe.claude_denies(command), "add a Bash(...) deny to config/claude/settings.json")
                self.assertTrue(probe.pi_denies(command), "add a bash deny to config/pi/pi-permission-system.jsonc")

    def test_claude_and_pi_allow_pane_commands(self):
        probe = OnePasswordSessionProbeTests()
        for command in self.ALLOWED:
            with self.subTest(command=command):
                self.assertFalse(probe.claude_denies(command))
                self.assertFalse(probe.pi_denies(command))

    def test_pi_kills_only_literal_session_ids(self):
        # Pi takes the last matching rule, and Nix's toJSON sorts the keys it deploys.
        def decision(command):
            result = None
            for pattern, action in sorted(TerraformFreezeTests.pi_bash_rules().items()):
                if OnePasswordSessionProbeTests.glob_matches(pattern, command):
                    result = action
            return result

        for command in ("rex kill session:01a251c0-177b-763d-bd19-64030bb17836", "rex session kill session:abc session:def"):
            with self.subTest(command=command):
                self.assertEqual(decision(command), "allow")
        for command in self.KILLS + (
            "rex kill session:abc block:def",
            "rex session kill session:abc block:def",
            "rex kill session:abc $other",
            'rex kill "$s"',
            "rex kill block:def",
            "rex -S devbox kill session:abc",
        ):
            with self.subTest(command=command):
                self.assertEqual(decision(command), "deny")

    @unittest.skipUnless(shutil.which("codex"), "codex CLI required")
    def test_codex_execpolicy_forbids_rex_kill(self):
        rules = []
        for path in sorted((ROOT / "config/codex/rules").glob("*.rules")):
            rules += ["-r", str(path)]

        def decision(command):
            out = subprocess.run(
                ["codex", "execpolicy", "check", *rules, "--", *shlex.split(command)],
                capture_output=True, text=True, cwd=tempfile.gettempdir(), check=True,
            )
            return json.loads(out.stdout).get("decision")

        for command in ("rex kill block:abc", "rex session kill work"):
            with self.subTest(command=command):
                self.assertEqual(decision(command), "forbidden")
        for command in ("rex block close block:abc", "rex window close window:abc"):
            with self.subTest(command=command):
                self.assertNotEqual(decision(command), "forbidden")


class CodexCommandPolicyTests(unittest.TestCase):
    """Command blocks belong in config/codex/rules (execpolicy). New hook
    scripts duplicate that mechanism; add one here only with a reason."""

    KNOWN_HOOKS = {"vault_restore_guard.py", "test_vault_restore_guard.py"}

    def test_no_new_codex_hook_scripts(self):
        hooks = {p.name for p in (ROOT / "config/codex/hooks").glob("*") if p.is_file()}
        self.assertEqual(set(), hooks - self.KNOWN_HOOKS)

class HarnessContextLeakTests(unittest.TestCase):
    """bin/hey-task-macos once shipped 60 lines of pasted agent-harness context
    after its exec line. Injected context must never land in tracked files."""

    MARKERS = ("<subdirectory_" + "agents_context>", "<agents_" + "file path=")

    def test_no_injected_harness_context_in_tracked_files(self):
        files = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
        offenders = []
        for name in files.decode().split("\0"):
            path = ROOT / name
            if not name or not path.is_file() or path.is_symlink():
                continue
            try:
                text = path.read_text(errors="ignore")
            except OSError:
                continue
            if any(marker in text for marker in self.MARKERS):
                offenders.append(name)
        self.assertEqual([], offenders)

if __name__ == "__main__":
    unittest.main()
