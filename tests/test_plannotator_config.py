import json
import pathlib
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
CLEANUP = ROOT / "modules/agents/plannotator/cleanup_codex.py"


class PlannotatorCodexCleanupTests(unittest.TestCase):
    def test_cleanup_removes_only_plannotator_hooks_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            hooks = pathlib.Path(directory) / "hooks.json"
            hooks.write_text(
                json.dumps(
                    {
                        "hooks": {
                            "Stop": [
                                {
                                    "hooks": [
                                        {
                                            "type": "command",
                                            "command": "notify",
                                        },
                                        {
                                            "type": "command",
                                            "command": "/nix/store/plannotator/bin/plannotator",
                                            "timeout": 345600,
                                        },
                                    ]
                                },
                                {
                                    "hooks": [
                                        {
                                            "type": "command",
                                            "command": "plannotator review",
                                        }
                                    ]
                                },
                            ]
                        }
                    }
                ),
                encoding="utf-8",
            )

            for _ in range(2):
                subprocess.run(
                    ["python3", str(CLEANUP), "--codex-hooks", str(hooks)],
                    check=True,
                )

            self.assertEqual(
                json.loads(hooks.read_text(encoding="utf-8")),
                {
                    "hooks": {
                        "Stop": [
                            {
                                "hooks": [
                                    {
                                        "type": "command",
                                        "command": "notify",
                                    }
                                ]
                            }
                        ]
                    }
                },
            )


class PlannotatorSourceContractTests(unittest.TestCase):
    def test_claude_only_declares_the_pstack_plugin(self):
        module = (ROOT / "modules/agents/claude/default.nix").read_text()
        settings = json.loads(
            (ROOT / "config/claude/settings.json").read_text(encoding="utf-8")
        )
        self.assertNotIn("claude-duckdb-skills-plugin", module)
        self.assertNotIn("duckdb-skills@claude-plugins-official", json.dumps(settings))
        self.assertEqual(settings["enabledPlugins"], {"pstack@cursor-plugins": True})
        marketplace = settings["extraKnownMarketplaces"]
        self.assertEqual(set(marketplace), {"cursor-plugins"})
        self.assertEqual(
            marketplace["cursor-plugins"]["source"],
            {"source": "directory", "path": "~/.claude/pstack-marketplace"},
        )
        self.assertFalse(marketplace["cursor-plugins"]["autoUpdate"])

    def test_claude_bootstrap_keeps_native_plannotator_and_removes_retired_plugins(self):
        module = (ROOT / "modules/agents/claude/default.nix").read_text()
        bootstrap = module.split("home.activation.claude-settings-bootstrap", 1)[1]
        script = textwrap.dedent(
            bootstrap.split("<<'PY'\n", 1)[1].split("\n          PY", 1)[0]
        )
        hooks = {
            "SessionStart": [{"hooks": [{"type": "command", "command": "herdr hook"}]}]
        }
        with tempfile.TemporaryDirectory() as directory:
            target = pathlib.Path(directory) / "settings.json"
            target.write_text(
                json.dumps(
                    {
                        "enabledPlugins": {
                            "plannotator@plannotator": True,
                            "claude-code-wakatime@wakatime": True,
                            "duckdb-skills@claude-plugins-official": True,
                        },
                        "extraKnownMarketplaces": {
                            "plannotator": {},
                            "wakatime": {
                                "source": {
                                    "source": "github",
                                    "repo": "wakatime/claude-code-wakatime",
                                }
                            },
                        },
                        "hooks": hooks,
                    }
                )
            )
            for plugin_enabled in (True, False):
                runtime = json.loads(target.read_text())
                runtime["enabledPlugins"]["plannotator@plannotator"] = plugin_enabled
                target.write_text(json.dumps(runtime))
                subprocess.run(
                    [
                        sys.executable,
                        "-c",
                        script,
                        str(target),
                        str(ROOT / "config/claude/settings.json"),
                        "true",
                        "true",
                    ],
                    check=True,
                )
                settings = json.loads(target.read_text())
                template = json.loads((ROOT / "config/claude/settings.json").read_text())
                template["extraKnownMarketplaces"]["cursor-plugins"]["source"]["path"] = str(
                    target.parent / "pstack-marketplace"
                )
                self.assertEqual(
                    settings["enabledPlugins"],
                    {**template["enabledPlugins"], "plannotator@plannotator": plugin_enabled},
                )
                self.assertEqual(
                    settings["extraKnownMarketplaces"],
                    {**template["extraKnownMarketplaces"], "plannotator": {}},
                )
                self.assertEqual(settings["hooks"], hooks)

    def test_claude_bootstrap_keeps_runtime_settings_and_applies_template_removals(self):
        module = (ROOT / "modules/agents/claude/default.nix").read_text()
        bootstrap = module.split("home.activation.claude-settings-bootstrap", 1)[1]
        script = textwrap.dedent(
            bootstrap.split("<<'PY'\n", 1)[1].split("\n          PY", 1)[0]
        )
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            target = root / "settings.json"
            template_path = root / "template.json"

            def run(template):
                template_path.write_text(json.dumps(template))
                subprocess.run(
                    [sys.executable, "-c", script, str(target), str(template_path), "true", "true"],
                    check=True,
                )
                return json.loads(target.read_text())

            base = json.loads((ROOT / "config/claude/settings.json").read_text())
            base["permissions"]["allow"] = ["Read(**)", "Bash(old:*)"]
            base["autoMode"] = {"environment": ["template env"]}
            target.write_text("{}")
            run(base)

            live = json.loads(target.read_text())
            live["permissions"]["allow"].append("Bash(gh auth token:*)")
            live["autoMode"]["allow"] = ["$defaults", "runtime rule"]
            live["autoMode"]["environment"].append("runtime env")
            live["agentPushNotifEnabled"] = True
            live["permissions"]["defaultMode"] = "plan"
            target.write_text(json.dumps(live))

            updated = json.loads(json.dumps(base))
            updated["permissions"]["allow"] = ["Read(**)", "Bash(new:*)"]
            for _ in range(2):
                settings = run(updated)
                self.assertEqual(
                    settings["permissions"]["allow"],
                    ["Read(**)", "Bash(new:*)", "Bash(gh auth token:*)"],
                )
                self.assertEqual(settings["permissions"]["defaultMode"], "auto")
                self.assertEqual(settings["autoMode"]["allow"], ["$defaults", "runtime rule"])
                self.assertEqual(
                    settings["autoMode"]["environment"], ["template env", "runtime env"]
                )
                self.assertTrue(settings["agentPushNotifEnabled"])

            del updated["autoMode"]
            self.assertNotIn("autoMode", run(updated))

    def test_pstack_only_bootstrap_preserves_all_other_settings(self):
        module = (ROOT / "modules/agents/claude/default.nix").read_text()
        bootstrap = module.split("home.activation.claude-settings-bootstrap", 1)[1]
        script = textwrap.dedent(
            bootstrap.split("<<'PY'\n", 1)[1].split("\n          PY", 1)[0]
        )
        existing = {
            "permissions": {"defaultMode": "plan", "deny": ["Bash(*)"]},
            "env": {"LOCAL_SETTING": "keep"},
            "alwaysThinkingEnabled": False,
            "effortLevel": "low",
            "hooks": {
                "Stop": [{"hooks": [{"type": "command", "command": "local hook"}]}]
            },
            "enabledPlugins": {"local@private": False},
            "extraKnownMarketplaces": {"private": {"autoUpdate": True}},
        }
        with tempfile.TemporaryDirectory() as directory:
            target = pathlib.Path(directory) / "settings.json"
            target.write_text(json.dumps(existing))
            expected = {
                **existing,
                "enabledPlugins": {"local@private": False, "pstack@cursor-plugins": True},
                "extraKnownMarketplaces": {
                    "private": {"autoUpdate": True},
                    "cursor-plugins": {
                        "source": {
                            "source": "directory",
                            "path": str(target.parent / "pstack-marketplace"),
                        },
                        "autoUpdate": False,
                    },
                },
            }
            for _ in range(2):
                subprocess.run(
                    [
                        sys.executable,
                        "-c",
                        script,
                        str(target),
                        str(ROOT / "config/claude/settings.json"),
                        "false",
                        "true",
                    ],
                    check=True,
                )
                self.assertEqual(json.loads(target.read_text()), expected)

    def test_claude_bootstrap_keeps_enabled_agento11y_plugin_and_pstack(self):
        module = (ROOT / "modules/agents/claude/default.nix").read_text()
        bootstrap = module.split("home.activation.claude-settings-bootstrap", 1)[1]
        script = textwrap.dedent(
            bootstrap.split("<<'PY'\n", 1)[1].split("\n          PY", 1)[0]
        )
        hooks = {
            "SessionStart": [{"hooks": [{"type": "command", "command": "herdr hook"}]}]
        }
        agento11y_marketplace = {
            "source": {"source": "github", "repo": "grafana/agento11y"}
        }
        with tempfile.TemporaryDirectory() as directory:
            target = pathlib.Path(directory) / "settings.json"
            target.write_text(
                json.dumps(
                    {
                        "enabledPlugins": {
                            "agento11y-claude-code@agento11y": True,
                            "pstack@cursor-plugins": False,
                        },
                        "extraKnownMarketplaces": {
                            "agento11y": agento11y_marketplace,
                            "cursor-plugins": {
                                "source": {
                                    "source": "directory",
                                    "path": "/stale/pstack",
                                },
                                "autoUpdate": True,
                            },
                        },
                        "hooks": hooks,
                    }
                )
            )
            for _ in range(2):
                subprocess.run(
                    [
                        sys.executable,
                        "-c",
                        script,
                        str(target),
                        str(ROOT / "config/claude/settings.json"),
                        "true",
                        "true",
                    ],
                    check=True,
                )
                settings = json.loads(target.read_text())
                self.assertEqual(
                    settings["enabledPlugins"],
                    {
                        "pstack@cursor-plugins": True,
                        "agento11y-claude-code@agento11y": True,
                    },
                )
                cursor_plugins = settings["extraKnownMarketplaces"]["cursor-plugins"]
                self.assertEqual(
                    cursor_plugins["source"]["path"],
                    str(target.parent / "pstack-marketplace"),
                )
                self.assertFalse(cursor_plugins["autoUpdate"])
                self.assertEqual(
                    settings["extraKnownMarketplaces"]["agento11y"],
                    agento11y_marketplace,
                )
                self.assertEqual(settings["hooks"], hooks)

    def test_codex_plan_hooks_and_skills_remain_absent(self):
        module = (ROOT / "modules/agents/plannotator/default.nix").read_text(
            encoding="utf-8"
        )
        skills = (ROOT / "skills/flake.nix").read_text(encoding="utf-8")

        self.assertNotIn("${./configure.py}", module)
        self.assertNotIn("--codex-config", module)
        self.assertIn("plannotator-codex-cleanup", module)
        self.assertNotIn("inputs.plannotator", skills)
        self.assertNotIn('from = "plannotator"', skills)

    def test_plugins_are_unmanaged_and_other_integrations_remain(self):
        module = (ROOT / "modules/agents/plannotator/default.nix").read_text(
            encoding="utf-8"
        )
        claude_module = (ROOT / "modules/agents/claude/default.nix").read_text(
            encoding="utf-8"
        )
        claude = json.loads(
            (ROOT / "config/claude/settings.json").read_text(encoding="utf-8")
        )

        self.assertIn('version = "0.29.17"', module)
        self.assertIn("piExtensionVersion = version;", module)
        self.assertIn('env.PLANNOTATOR_INBOX_TOOL = "1";', module)
        self.assertIn("npm:@plannotator/pi-extension@${piExtensionVersion}", module)
        self.assertIn("extensions = [ ];", module)
        self.assertNotIn("omp-plannotator-plugin", module)
        self.assertNotIn("plannotator-claude-plugin", module)
        self.assertIn("herdrEnabled = config.modules.shell.herdr.enable;", module)
        self.assertNotIn("plannotator@plannotator", claude["enabledPlugins"])
        self.assertNotIn("plannotator", claude["extraKnownMarketplaces"])
        self.assertNotIn("claude-duckdb-skills-plugin", claude_module)
        self.assertFalse((ROOT / ".claude-plugin/marketplace.json").exists())
        self.assertFalse((ROOT / ".claudelint.toml").exists())
        self.assertFalse(any((ROOT / "config/claude/plugins").rglob("plugin.json")))


if __name__ == "__main__":
    unittest.main()
