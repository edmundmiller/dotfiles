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


@unittest.skipUnless(shutil.which("lua"), "Lua is required to execute Hyprland bindings")
class PluginBindingsTest(unittest.TestCase):
    def test_alt_tab_override_follows_plugin_enablement_on_reload(self) -> None:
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
                'local bindings = {["ALT + TAB"] = "stock"}\n'
                "hl = {\n"
                "  unbind = function(key) bindings[key] = nil end,\n"
                "  bind = function() end, layer_rule = function() end,\n"
                "  define_submap = function(_, body) body() end,\n"
                "  dsp = {global = function() end, no_op = function() end}\n"
                "}\n"
                "o = {\n"
                "  bind = function(key, _, command) bindings[key] = command end,\n"
                "  bind_hold = function() end\n"
                "}\n"
                "dofile(arg[1])\n"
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
