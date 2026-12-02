-- Keep only your personal keybinding overrides here. Add new bindings or
-- unbind defaults before replacing them.

-- See current bindings and descriptions:
--   omarchy menu keybindings --print

-- To disable every Omarchy default binding, set this in
-- ~/.config/hypr/hyprland.lua before require("default.hypr.omarchy"), then add
-- only the bindings you want below:
--   omarchy_default_bindings = false

-- To disable all preinstalled app/webapp bindings, set:
--   omarchy_preinstalled_bindings = false

-- Add a new binding.
-- o.bind("SUPER + SHIFT + R", "SSH", "alacritty -e ssh your-server")

-- Change an existing binding by unbinding it first, then binding the key again.
-- This example changes SUPER+SPACE from the launcher to the Omarchy root menu.
-- hl.unbind("SUPER + SPACE")
-- o.bind("SUPER + SPACE", "Omarchy menu", "omarchy-menu toggle root")

-- Disable a default binding without replacing it.
-- hl.unbind("SUPER + SHIFT + B")

-- Logitech MX Keys examples:
-- o.bind("SUPER + SHIFT + S", nil, "omarchy-capture-screenshot")
-- o.bind("SUPER + H", nil, "voxtype record toggle")
-- o.bind("SUPER + PERIOD", nil, "omarchy-shell shell toggle omarchy.emojis")

-- Replace Omarchy's Voxtype bindings. The global dispatcher forwards both
-- press and release for hold-to-talk; the command binding is an explicit toggle.
hl.unbind("F9")
hl.unbind("SUPER + CTRL + X")
hl.bind("F9", hl.dsp.global("anomaly.hex:dictation"))
o.bind("SUPER + CTRL + X", "Toggle Hex dictation", "hex dictation toggle")

-- Open Omarchy Spotify instead of the stock Music app.
hl.unbind("SUPER + SHIFT + M")
o.bind("SUPER + SHIFT + M", "Music", "omarchy shell -q quickshell.spotify.player togglePlayer")

-- Keep Super+Space as the stock menu while trying omacast.
o.bind("ALT + SPACE", "omacast launcher", hl.dsp.global("omacast:toggle"), { submap_universal = true })
hl.define_submap("omacast", function()
  hl.bind("SUPER + F24", hl.dsp.no_op())
end)
hl.layer_rule({ match = { namespace = "^omacast$" }, blur = true, ignore_alpha = 0.3 })

o.bind("SUPER + SHIFT + R", "Omastorm radar", "omarchy shell shell toggle com.omastorm.radar '{}'")
o.bind("SUPER + D", "Infomarchy dashboard", "omarchy-shell shell toggle nixfred.infomarchy '{}'")
o.bind("SUPER + I", "Toggle desktop dashboard", "omarchy-shell infomarchy toggleDashboard")
o.bind("SUPER + SHIFT + I", "Infomarchy privacy", "omarchy-shell infomarchy togglePrivacy")

-- Load only this pinned plugin's bindings, never every installed plugin's code.
local omalt_tab = os.getenv("HOME") .. "/.config/omarchy/plugins/io.github.codesmith28.omalt-tab/hypr/bindings.lua"
local omalt_tab_file = io.open(omalt_tab, "r")
if omalt_tab_file then
  omalt_tab_file:close()
  -- Read desired enablement even when the shell has not started yet.
  local config = os.getenv("HOME") .. "/.config/omarchy/shell.json"
  local enabled = io.popen([[jq -e '
    any(.plugins[]?; .id == "io.github.codesmith28.omalt-tab")
    and all(.disabledPlugins[]?; . != "io.github.codesmith28.omalt-tab")
  ' ']] .. config:gsub("'", "'\\''") .. "' 2>/dev/null")
  if enabled then
    local active = enabled:read("*l") == "true"
    enabled:close()
    if active then dofile(omalt_tab) end
  end
end

-- F13's physical keycode is 191; the default XKB map names it XF86Tools.
-- Bind the pedal by keycode so that mapping cannot swallow dictation.
o.bind_hold("code:191", "Start dictation (F13 foot pedal)", "omarchy-dictation start", "Stop dictation (F13 foot pedal)", "omarchy-dictation stop")
