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

-- Replace Omarchy's Voxtype bindings with Blood Hex through Omarchy's adapter:
-- F9 holds to talk, and the chord toggles.
hl.unbind("F9")
hl.unbind("SUPER + CTRL + X")
o.bind_hold("F9", "Start dictation", "omarchy-dictation start", "Stop dictation", "omarchy-dictation stop")
o.bind("SUPER + CTRL + X", "Toggle Hex dictation", "omarchy-dictation toggle")

-- Open Omarchy Spotify instead of the stock Music app.
hl.unbind("SUPER + SHIFT + M")
o.bind("SUPER + SHIFT + M", "Music", "omarchy shell -q quickshell.spotify.player togglePlayer")

-- Window management: sxhkd's Super and Spaceman's three-modifier Hyper.
-- Use Omarchy's workspace helpers so numbers still target the current monitor.
-- Shift sends windows without following, matching Spaceman and the old bspwmrc.
for _, modifier in ipairs({ "SUPER", "SUPER + CTRL + ALT" }) do
  for _, direction in ipairs({
    { "H", "l", "left" }, { "J", "d", "down" },
    { "K", "u", "up" }, { "L", "r", "right" },
  }) do
    o.rebind(modifier .. " + " .. direction[1], "Focus window " .. direction[3], hl.dsp.focus({ direction = direction[2] }))
    o.rebind(modifier .. " + SHIFT + " .. direction[1], "Swap window " .. direction[3], hl.dsp.window.swap({ direction = direction[2] }))
  end

  for workspace = 1, 10 do
    local key = "code:" .. tostring(workspace + 9)
    o.rebind(modifier .. " + " .. key, "Switch to workspace " .. workspace, o.workspaces.focus(workspace))
    o.rebind(modifier .. " + SHIFT + " .. key, "Send window to workspace " .. workspace, o.workspaces.move_window(workspace, false))
  end

  o.rebind(modifier .. " + F", "Toggle window floating/tiling", hl.dsp.window.float({ action = "toggle" }))
  o.rebind(modifier .. " + TAB", "Former workspace", hl.dsp.focus({ workspace = "previous_per_monitor" }))
  o.rebind(modifier .. " + SLASH", "Toggle window split", hl.dsp.layout("togglesplit"))
  o.rebind(modifier .. " + BACKSLASH", "Toggle scratchpad", hl.dsp.workspace.toggle_special("scratchpad"))
  o.rebind(modifier .. " + SHIFT + BACKSLASH", "Send window to scratchpad", hl.dsp.window.move({ workspace = "special:scratchpad", follow = false }))
  o.rebind(modifier .. " + code:20", "Shrink window width", hl.dsp.window.resize({ x = -40, y = 0, relative = true }))
  o.rebind(modifier .. " + code:21", "Grow window width", hl.dsp.window.resize({ x = 40, y = 0, relative = true }))
end

-- sxhkd toggles: F floats, Ctrl+F is true fullscreen, T cycles layouts.
-- Keep Super+Shift+F for Omarchy's file manager.
o.rebind("SUPER + CTRL + F", "Full screen", hl.dsp.window.fullscreen({ mode = "fullscreen" }))
o.rebind("SUPER + T", "Cycle workspace layout", "omarchy-hyprland-workspace-layout-toggle")
-- Match the stock Quake console's physical key binding so it is removed too.
o.rebind("SUPER + code:49", "Toggle scratchpad", hl.dsp.workspace.toggle_special("scratchpad"))
o.rebind("SUPER + SHIFT + code:49", "Send window to scratchpad", hl.dsp.window.move({ workspace = "special:scratchpad", follow = false }))
o.bind("SUPER + B", "Toggle BakkesMod", hl.dsp.workspace.toggle_special("bakkesmod"))
o.bind("SUPER + F11", "Toggle LG for gaming", require("hypr.monitors").toggle_lg)
o.bind("SUPER + CTRL + G", "Toggle LG display", require("hypr.monitors").toggle_lg)

-- Spaceman's fullscreen layout has no exact equivalent: maximize the tile,
-- keeping the bar visible. Directional moves swap rather than nest tiles.
o.rebind("SUPER + CTRL + ALT + SHIFT + F", "Maximize window", hl.dsp.window.fullscreen({ mode = "maximized" }))
o.rebind("SUPER + CTRL + ALT + grave", "Focus next window", hl.dsp.window.cycle_next())

-- sxhkd arrow resizing and floating-window movement, in 40-pixel steps.
-- Hyprland resizes width/height rather than selecting a particular BSPWM edge.
for _, direction in ipairs({
  { "LEFT", -40, 0 }, { "DOWN", 0, 40 },
  { "UP", 0, -40 }, { "RIGHT", 40, 0 },
}) do
  local key, x, y = direction[1], direction[2], direction[3]
  local axis = x == 0 and "height" or "width"
  o.rebind("SUPER + " .. key, "Grow window " .. axis, hl.dsp.window.resize({ x = math.abs(x), y = math.abs(y), relative = true }))
  o.rebind("SUPER + CTRL + " .. key, "Shrink window " .. axis, hl.dsp.window.resize({ x = -math.abs(x), y = -math.abs(y), relative = true }))
  o.rebind("SUPER + SHIFT + " .. key, "Move window " .. key:lower(), hl.dsp.window.move({ x = x, y = y, relative = true }))
end

-- Keep the local TaskNotes capture shortcut when Tnarchy is installed.
local capture = os.getenv("HOME") .. "/.config/omarchy/plugins/io.github.edmundmiller.tnarchy/scripts/capture-selection.sh"
local capture_file = io.open(capture, "r")
if capture_file then
  capture_file:close()
  o.rebind("SUPER + SHIFT + A", "Add selection to Tnarchy", capture)
end

-- Keep Super+Space as the stock menu while trying omacast.
hl.unbind("ALT + SPACE")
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

-- >>> omamail default mail client, do not edit by hand
hl.unbind("SUPER + SHIFT + E")
hl.unbind("SUPER + SHIFT + ALT + E")
o.bind("SUPER + SHIFT + E", "Email", "gtk-launch dev.huacnlee.omamail")
o.bind("SUPER + SHIFT + ALT + E", "New email", "xdg-open mailto:")
-- <<< omamail default mail client
