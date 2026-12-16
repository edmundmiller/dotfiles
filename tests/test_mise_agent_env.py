"""mise's environment in agent shells, and beside fnm in interactive ones."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "modules/agents/claude/claude-mise-env-hook.py"
CLEANUP = ROOT / "modules/agents/claude/claude-stale-hook-cleanup.py"
COMMAND = "$HOME/.claude/hooks/mise-env.sh"


class ClaudeMiseEnvHookTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.settings = self.tmp / "settings.json"

    def register(self):
        subprocess.run([sys.executable, str(HOOK), str(self.settings)], check=True)
        return json.loads(self.settings.read_text())

    def commands(self, data):
        return [hook["command"] for entry in data["hooks"]["SessionStart"] for hook in entry["hooks"]]

    def test_registers_once_beside_the_runtime_hooks(self):
        runtime = {"hooks": [{"type": "command", "command": "rex session-start"}]}
        self.settings.write_text(json.dumps({"model": "x", "hooks": {"SessionStart": [runtime]}}))
        self.register()
        data = self.register()
        self.assertEqual(self.commands(data), ["rex session-start", COMMAND])
        self.assertEqual(data["model"], "x")

    def test_settings_without_hooks_gain_the_hook(self):
        self.settings.write_text("{}")
        self.assertEqual(self.commands(self.register()), [COMMAND])

    def test_cleanup_drops_the_hook_once_its_script_is_gone(self):
        self.settings.write_text("{}")
        self.register()
        hooks = self.tmp / "hooks"
        hooks.mkdir()
        (hooks / "mise-env.sh").write_text("")
        subprocess.run([sys.executable, str(CLEANUP), str(self.settings)], check=True)
        self.assertEqual(self.commands(json.loads(self.settings.read_text())), [COMMAND])
        (hooks / "mise-env.sh").unlink()
        subprocess.run([sys.executable, str(CLEANUP), str(self.settings)], check=True)
        self.assertNotIn("SessionStart", json.loads(self.settings.read_text()).get("hooks", {}))


@unittest.skipUnless(shutil.which("zsh"), "zsh required")
class FnmLazyLoadTests(unittest.TestCase):
    """config/fnm/lazy.zsh puts fnm on PATH underneath mise's environment."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        for name in ("fnm-node", "mise-node"):
            tool = self.tmp / name
            tool.mkdir()
            (tool / "node").write_text(f"#!/bin/sh\necho {name}\n")
            (tool / "node").chmod(0o755)
        (self.bin / "fnm").write_text(f'#!/bin/sh\necho \'export PATH="{self.tmp}/fnm-node:$PATH"\'\n')
        # Like mise, this stand-in applies its tool once and then leaves
        # anything prepended later in front, until it is deactivated.
        (self.bin / "mise").write_text(
            f"""#!/bin/sh
case "$1" in
deactivate) echo 'export PATH="$MISE_TEST_BASE"; unset __MISE_DIFF MISE_TEST_BASE' ;;
activate) echo '_mise_hook() {{ :; }}'; echo 'eval "$(command mise hook-env -s zsh)"' ;;
hook-env)
  [ -n "$MISE_TEST_PINNED" ] && [ -z "$__MISE_DIFF" ] &&
    echo 'export MISE_TEST_BASE="$PATH" __MISE_DIFF=1 PATH="{self.tmp}/mise-node:$PATH"' ;;
esac
exit 0
"""
        )
        for name in ("fnm", "mise"):
            (self.bin / name).chmod(0o755)

    def node(self, setup, pinned):
        script = f'{setup}\nsource "{ROOT}/config/fnm/lazy.zsh"\nnode'
        result = subprocess.run(
            ["zsh", "-fc", script],
            env={"PATH": f"/first:{self.bin}:/usr/bin:/bin", "MISE_TEST_PINNED": pinned, "HOME": str(self.tmp)},
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def test_stand_in_reproduces_the_shadowing_this_guards_against(self):
        late_fnm = 'eval "$(mise hook-env -s zsh)"; eval "$(fnm env)"; command node'
        result = subprocess.run(
            ["zsh", "-fc", late_fnm],
            env={"PATH": f"/first:{self.bin}:/usr/bin:/bin", "MISE_TEST_PINNED": "1", "HOME": str(self.tmp)},
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.stdout.strip(), "fnm-node")

    def test_project_pin_wins_in_an_activated_interactive_shell(self):
        self.assertEqual(self.node('eval "$(mise activate zsh)"', "1"), "mise-node")

    def test_project_pin_wins_in_an_agent_shell_that_only_ran_hook_env(self):
        self.assertEqual(self.node('eval "$(mise hook-env -s zsh)"', "1"), "mise-node")

    def test_fnm_serves_directories_mise_does_not_pin(self):
        self.assertEqual(self.node('eval "$(mise activate zsh)"', ""), "fnm-node")
        self.assertEqual(self.node("", ""), "fnm-node")


if __name__ == "__main__":
    unittest.main()
