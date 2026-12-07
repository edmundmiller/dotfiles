import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

BINDINGS = (
    Path(__file__).resolve().parents[1]
    / "hosts/meshify/omarchy/config/hypr/bindings.lua"
)
PLUGIN_ID = "io.github.codesmith28.omalt-tab"


@unittest.skipUnless(
    shutil.which("lua"), "Lua is required to execute Hyprland bindings"
)
class PluginBindingsTest(unittest.TestCase):
    def test_window_bindings_survive_plugin_enablement_changes_on_reload(self) -> None:
        with tempfile.TemporaryDirectory(prefix="omarchy '$ ") as directory:
            home = Path(directory)
            config = home / ".config/omarchy/shell.json"
            plugin = config.parent / "plugins" / PLUGIN_ID / "hypr/bindings.lua"
            plugin.parent.mkdir(parents=True)
            plugin.write_text(
                'hl.unbind("ALT + TAB")\n'
                'o.bind("ALT + TAB", "Plugin switcher", "plugin")\n'
            )
            harness = home / "reload.lua"
            harness.write_text(
                'local bindings = {["ALT + TAB"] = "stock",\n'
                '  ["SUPER + code:49"] = "qconsole",\n'
                '  ["SUPER + SHIFT + code:49"] = "qconsole"}\n'
                "local function dispatch(action)\n"
                "  return function(args) return {action = action, args = args} end\n"
                "end\n"
                "hl = {\n"
                "  unbind = function(key) bindings[key] = nil end,\n"
                "  bind = function() end, layer_rule = function() end,\n"
                "  define_submap = function(_, body) body() end,\n"
                "  dsp = {global = function() end, no_op = function() end,\n"
                "    focus = dispatch('focus'), layout = dispatch('layout'),\n"
                "    workspace = {toggle_special = dispatch('scratchpad')},\n"
                "    window = {swap = dispatch('swap'), float = dispatch('float'),\n"
                "      move = dispatch('move'), resize = dispatch('resize'),\n"
                "      fullscreen = dispatch('fullscreen'), cycle_next = dispatch('cycle')}\n"
                "  }\n"
                "}\n"
                "o = {\n"
                "  bind = function(key, _, command) bindings[key] = command end,\n"
                "  bind_hold = function() end,\n"
                "  workspaces = {focus = dispatch('workspace'),\n"
                "    move_window = function(slot, follow)\n"
                "      return {action = 'send', args = {slot = slot, follow = follow}}\n"
                "    end}\n"
                "}\n"
                "o.rebind = function(key, description, command)\n"
                "  hl.unbind(key); o.bind(key, description, command)\n"
                "end\n"
                "dofile(arg[1])\n"
                "for _, mod in ipairs({'SUPER', 'SUPER + CTRL + ALT'}) do\n"
                "  for key, direction in pairs({H = 'l', J = 'd', K = 'u', L = 'r'}) do\n"
                "    local focus = bindings[mod .. ' + ' .. key]\n"
                "    assert(focus.action == 'focus' and focus.args.direction == direction)\n"
                "    local swap = bindings[mod .. ' + SHIFT + ' .. key]\n"
                "    assert(swap.action == 'swap' and swap.args.direction == direction)\n"
                "  end\n"
                "  for code, slot in pairs({[10] = 1, [18] = 9, [19] = 10}) do\n"
                "    assert(bindings[mod .. ' + code:' .. code].args == slot)\n"
                "    local send = bindings[mod .. ' + SHIFT + code:' .. code]\n"
                "    assert(send.action == 'send' and send.args.slot == slot)\n"
                "    assert(send.args.follow == false)\n"
                "  end\n"
                "  assert(bindings[mod .. ' + F'].action == 'float')\n"
                "  assert(bindings[mod .. ' + TAB'].args.workspace == 'previous_per_monitor')\n"
                "  assert(bindings[mod .. ' + SLASH'].args == 'togglesplit')\n"
                "  assert(bindings[mod .. ' + code:20'].args.x == -40)\n"
                "  assert(bindings[mod .. ' + code:21'].args.x == 40)\n"
                "  assert(bindings[mod .. ' + BACKSLASH'].args == 'scratchpad')\n"
                "  local scratch = bindings[mod .. ' + SHIFT + BACKSLASH']\n"
                "  assert(scratch.args.workspace == 'special:scratchpad')\n"
                "  assert(scratch.args.follow == false)\n"
                "end\n"
                "assert(bindings['SUPER + CTRL + F'].args.mode == 'fullscreen')\n"
                "assert(bindings['SUPER + CTRL + ALT + SHIFT + F'].args.mode == 'maximized')\n"
                "assert(bindings['SUPER + CTRL + ALT + grave'].action == 'cycle')\n"
                "assert(bindings['SUPER + code:49'].args == 'scratchpad')\n"
                "local grave_send = bindings['SUPER + SHIFT + code:49']\n"
                "assert(grave_send.args.workspace == 'special:scratchpad')\n"
                "assert(grave_send.args.follow == false)\n"
                "assert(bindings['SUPER + LEFT'].args.x == 40)\n"
                "assert(bindings['SUPER + CTRL + DOWN'].args.y == -40)\n"
                "assert(bindings['SUPER + SHIFT + LEFT'].args.x == -40)\n"
                "assert(bindings['SUPER + SHIFT + UP'].args.y == -40)\n"
                'print(bindings["ALT + TAB"] or "unbound")\n'
            )
            enabled = {"plugins": [{"id": PLUGIN_ID}]}
            cases = [
                (json.dumps(enabled), "plugin"),
                (json.dumps({"plugins": []}), "stock"),
                (json.dumps(enabled | {"disabledPlugins": [PLUGIN_ID]}), "stock"),
                ("{}", "stock"),
                ("not JSON", "stock"),
                (None, "stock"),
            ]
            for contents, expected in cases:
                with self.subTest(contents=contents):
                    if contents is None:
                        config.unlink()
                    else:
                        config.write_text(contents)
                    result = subprocess.run(
                        ["lua", str(harness), str(BINDINGS)],
                        env=dict(os.environ, HOME=str(home)),
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout.strip(), expected)


if __name__ == "__main__":
    unittest.main()
