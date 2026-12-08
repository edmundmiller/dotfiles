"""Exercise evaluated Plannotator options and generated activation scripts."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
NOTE_PATHS = {
    "pi": ".pi/agent/AGENTS.md",
    "claude": ".claude/rules/plannotator-inbox.md",
    "codex": ".codex/AGENTS.md",
    "opencode": ".config/opencode/AGENTS.md",
    "amp": ".config/amp/AGENTS.md",
}


def native_script(script):
    """Use native test tools without realizing fixture-only derivations."""
    return re.sub(
        r"/nix/store/[^/]+/bin/(diff|mkdir|mktemp|mv|jq)",
        lambda match: shutil.which(match[1]) or match[1],
        script,
    )


class PlannotatorModuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = os.environ.get("PLANNOTATOR_CONFIG")
        if fixture:
            cls.config = json.loads(Path(fixture).read_text())
        else:
            result = subprocess.run(
                [
                    "nix", "eval", "--json", "--impure", "--expr",
                    f"let flake = builtins.getFlake {json.dumps(str(ROOT))}; "
                    f"in import {ROOT / 'tests/plannotator-config.nix'} "
                    "{ inherit (flake) inputs; }",
                ],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )
            if result.returncode:
                raise RuntimeError(result.stderr)
            cls.config = json.loads(result.stdout)

    def test_enabled_agents_get_local_tools_and_instructions(self):
        enabled = self.config["enabled"]
        self.assertEqual(set(enabled["notes"]), set(NOTE_PATHS.values()))
        for note in enabled["notes"].values():
            self.assertIn("## Plannotator Inbox", note)
            self.assertIn(":::question", note)
        server = enabled["mcp"]["servers"]["plannotator-inbox"]
        self.assertTrue(server["enable"])
        self.assertEqual(server["transport"], "stdio")
        self.assertEqual(server["args"], ["inbox", "mcp"])
        self.assertEqual(server["excludeAgents"], ["pi"])
        self.assertTrue(server["command"].endswith("/bin/plannotator"))
        self.assertEqual(enabled["piPackages"][0]["source"], "npm:@plannotator/pi-extension@0.29.23")
        self.assertEqual(enabled["piPackages"][0]["extensions"], [])
        self.assertIn(".pi/agent/extensions/lazy-plannotator.ts", enabled["files"])

    def test_native_cli_keeps_integrations_and_launches_the_writable_binary(self):
        for scenario in ("nativeDarwin", "nativeLinux"):
            native = self.config[scenario]
            self.assertNotIn("plannotator", native["packages"])
            expected_home = "/tmp/plannotator native-module-test" if scenario == "nativeDarwin" else "/tmp/plannotator-module-test"
            self.assertEqual(native["command"], expected_home + "/.local/bin/plannotator")
            self.assertEqual(native["mcp"]["servers"]["plannotator-inbox"]["command"], native["command"])
            self.assertEqual(native["notes"], self.config["enabled"]["notes"])
            self.assertEqual(native["piPackages"], self.config["enabled"]["piPackages"])
            self.assertEqual(native["env"]["PLANNOTATOR_AUTO_UPDATE"], "1")
        darwin = self.config["nativeDarwin"]["services"]["plannotator-inbox"]["serviceConfig"]
        self.assertEqual(darwin["EnvironmentVariables"]["PLANNOTATOR_AUTO_UPDATE"], "1")
        linux = self.config["nativeLinux"]["services"]["plannotator-inbox"]
        self.assertEqual(linux["environment"]["PLANNOTATOR_AUTO_UPDATE"], "1")
        self.assertEqual(linux["serviceConfig"]["ExecStart"], "/tmp/plannotator-module-test/.local/bin/plannotator inbox --no-open")
        with tempfile.TemporaryDirectory(prefix="native inbox ") as directory:
            executable = Path(directory) / ".local/bin/plannotator"
            executable.parent.mkdir(parents=True)
            executable.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
            executable.chmod(0o755)
            script = self.config["nativeDarwin"]["startScript"].replace("/tmp/plannotator native-module-test", directory)
            result = subprocess.run(["/bin/sh", "-c", script], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines(), ["inbox", "--no-open"])
        self.assertIn("plannotator", self.config["enabled"]["packages"])
        self.assertTrue(self.config["enabled"]["command"].startswith("/nix/store/"))
        self.assertEqual(self.config["enabled"]["env"]["PLANNOTATOR_AUTO_UPDATE"], "0")

    def test_module_off_removes_every_integration(self):
        for scenario in ("disabled", "noAgents"):
            with self.subTest(scenario=scenario):
                disabled = self.config[scenario]
                self.assertFalse(disabled["enabled"])
                for key in ("packages", "piPackages", "files", "notes", "env"):
                    self.assertFalse(disabled[key], key)
                self.assertEqual(disabled["mcp"]["servers"], {})
                self.assertEqual(disabled["services"], {})

    def test_runtime_and_per_agent_switches_remove_only_that_agent(self):
        for group in ("runtimeOff", "perAgentOff"):
            for agent, path in NOTE_PATHS.items():
                with self.subTest(group=group, agent=agent):
                    result = self.config[group][agent]
                    self.assertEqual(set(result["notes"]), set(NOTE_PATHS.values()) - {path})
                    self.assertIn(agent, result["mcp"]["servers"]["plannotator-inbox"]["excludeAgents"])
                    if agent == "pi":
                        self.assertEqual(result["piPackages"], [])
                        self.assertEqual(result["files"], [])

    def test_prompt_and_mcp_switches_do_not_leave_misleading_notes(self):
        no_prompts = self.config["noPrompts"]
        self.assertEqual(no_prompts["notes"], {})
        self.assertTrue(no_prompts["mcp"]["servers"]["plannotator-inbox"]["enable"])
        self.assertTrue(no_prompts["piPackages"])
        for scenario in ("noMcp", "noServer"):
            self.assertEqual(set(self.config[scenario]["notes"]), {NOTE_PATHS["pi"]})
        self.assertTrue(self.config["claudeOnly"]["enabled"])
        self.assertEqual(set(self.config["claudeOnly"]["notes"]), {NOTE_PATHS["claude"]})

    def test_service_platforms_and_network_boundaries(self):
        darwin = self.config["darwin"]["services"]["plannotator-inbox"]["serviceConfig"]
        self.assertEqual(darwin["KeepAlive"], {"SuccessfulExit": False})
        self.assertEqual(darwin["Label"], "ai.plannotator.inbox")
        self.assertEqual(darwin["EnvironmentVariables"]["PLANNOTATOR_INBOX_LOGIN_ITEM"], "1")
        self.assertTrue(darwin["EnvironmentVariables"]["PLANNOTATOR_DATA_DIR"].endswith("/.plannotator"))
        self.assertTrue(darwin["RunAtLoad"])
        self.assertEqual(darwin["EnvironmentVariables"]["PLANNOTATOR_INBOX_TAILSCALE"], "0")
        self.assertEqual(darwin["Umask"], 0o077)
        linux = self.config["linux"]["services"]["plannotator-inbox"]
        self.assertEqual(linux["environment"]["PLANNOTATOR_INBOX_TAILSCALE"], "1")
        self.assertEqual(linux["serviceConfig"]["User"], "tester")
        self.assertTrue(linux["serviceConfig"]["ExecStart"].endswith(" inbox --no-open"))
        local = self.config["linuxLocal"]["services"]["plannotator-inbox"]
        self.assertEqual(local["environment"]["PLANNOTATOR_INBOX_TAILSCALE"], "0")
        self.assertNotIn("tailscaled.service", local["wants"])
        for scenario in ("darwin", "linux", "linuxLocal"):
            self.assertTrue(all(a["assertion"] for a in self.config[scenario]["assertions"]))
        for scenario in ("missingLogins", "serviceWithoutAgent"):
            self.assertFalse(all(a["assertion"] for a in self.config[scenario]["assertions"]))

    def test_homepage_links_to_the_tailnet_inbox_not_localhost(self):
        card = self.config["linux"]["homepage"]
        self.assertEqual(card["name"], "Plannotator Inbox")
        self.assertEqual(card["group"], "Home")
        self.assertEqual(card["href"], "https://inbox-test.cinnamon-rooster.ts.net:46033/")
        for scenario in ("darwin", "linuxLocal"):
            self.assertIsNone(self.config[scenario]["homepage"])

    def test_allowlist_merge_preserves_settings_and_rejects_malformed_config(self):
        script = self.config["linux"]["services"]["plannotator-inbox"]["preStart"]
        for original in (None, '{"theme":"dark","inboxTailscaleAllow":["old"]}', "[]", "broken"):
            with self.subTest(original=original), tempfile.TemporaryDirectory() as directory:
                home = Path(directory)
                data = home / ".plannotator"
                data.mkdir()
                target = data / "config.json"
                if original is not None:
                    target.write_text(original)
                command = native_script(script).replace("/tmp/plannotator-module-test", directory)
                result = subprocess.run(["/bin/sh", "-c", command], capture_output=True, text=True)
                if original in ("[]", "broken"):
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(target.read_text(), original)
                else:
                    self.assertEqual(result.returncode, 0, result.stderr)
                    expected = {"inboxTailscaleAllow": ["owner@example.com"]}
                    if original is not None:
                        expected["theme"] = "dark"
                    self.assertEqual(json.loads(target.read_text()), expected)
                    self.assertEqual(target.stat().st_mode & 0o777, 0o600)
                self.assertEqual(list(data.glob("config.json.*")), [])

    def test_claude_note_adoption_backs_up_only_untouched_upstream_note(self):
        canonical = ROOT / "config/agents/plannotator-inbox.md"
        script = native_script(self.config["disabled"]["migration"])
        script = re.sub(r"/nix/store/[^/]+-plannotator-inbox.md", str(canonical), script)
        for edited, formatted in ((False, False), (False, True), (True, True)):
            with self.subTest(edited=edited, formatted=formatted), tempfile.TemporaryDirectory() as directory:
                home = Path(directory)
                target = home / NOTE_PATHS["claude"]
                target.parent.mkdir(parents=True)
                text = canonical.read_text()
                if not formatted:
                    text = text.replace("-->\n\n##", "-->\n##")
                text += "\nMy own rule.\n" if edited else ""
                target.write_text(text)
                for _ in range(2):
                    subprocess.run(["/bin/sh", "-eu", "-c", script], env={**os.environ, "HOME": directory}, check=True)
                backups = list((home / ".local/state/plannotator/notes-backup").glob("*"))
                if edited:
                    self.assertEqual(target.read_text(), text)
                    self.assertEqual(backups, [])
                else:
                    self.assertFalse(target.exists())
                    self.assertEqual(len(backups), 1)
                    self.assertEqual(backups[0].read_text(), text)


if __name__ == "__main__":
    unittest.main()
