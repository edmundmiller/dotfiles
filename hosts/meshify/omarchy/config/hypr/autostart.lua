-- Extra autostart processes migrated from the pre-Quattro config.

-- Back up Omarchy's lock-screen blanking without suspending Meshify.
o.launch_on_start("hypridle -q")

-- Warm the display from sunset to sunrise using meshify's home coordinates.
o.launch_on_start("wlsunset -l 33.1 -L -96.8 -t 4000 -T 6500")

-- Omarchy tags games and handles fullscreen idle inhibition in games.lua.
o.window({ tag = "game" }, { workspace = "5 silent" })

-- Let Hyprland cover the scaled display without fullscreening Rocket League's untitled helper.
o.window({ class = "^steam_app_252950$", title = "^Rocket League.*$" }, {
  fullscreen_state = "2 0",
  sync_fullscreen = false,
  suppress_event = "fullscreen maximize",
})

-- A moment of desktop focus switches Remote Play to the desktop controller layout.
local function protect_game_focus(window)
  hl.window_rule({
    name = "meshify-1password-during-game",
    enabled = window ~= nil and o.has_tag(window, "game"),
    match = { class = "^(1[pP]assword|com\\.onepassword\\.OnePassword)$" },
    workspace = "2 silent",
    no_initial_focus = true,
    focus_on_activate = false,
    suppress_event = "maximize activate activatefocus",
  })
end

hl.on("window.active", protect_game_focus)
hl.on("config.reloaded", function()
  protect_game_focus(hl.get_active_window())
end)

-- Native Steam games get their tag in Omarchy's window.open handler, after
-- Hyprland has already applied initial workspace rules.
hl.on("window.open", function(window)
  -- Steam cannot raise Epic's game from a silent workspace for Remote Play.
  if window.class == "steam_app_4204752901" and window.title:match("^Fortnite%s*$") then
    hl.dispatch(hl.dsp.focus({ window = window }))
    hl.dispatch(hl.dsp.window.fullscreen({ window = window, mode = "fullscreen", action = "set" }))
  end
  if o.has_tag(window, "steam-game") and window.workspace.id > 0 and window.workspace.id ~= 5 then
    hl.dispatch(hl.dsp.window.move({ window = window, workspace = "5", follow = false }))
  end
end)

-- Non-Steam Proton games share this class with the injector and its untitled status window.
o.window({ class = "^steam_proton$", title = "^(BakkesModInjectorCpp|BakkesMod|)$", xwayland = true }, {
  tag = "-game",
  workspace = "special:bakkesmod silent",
  no_initial_focus = true,
  focus_on_activate = false,
})

-- The injector otherwise fills the workspace with a large white window.
o.window({ class = "^steam_proton$", title = "^BakkesModInjectorCpp$", xwayland = true }, {
  float = true,
  size = { 640, 480 },
  center = true,
})

-- Super+9 for Grok Bot, Super+0 for the live agent screens.
o.window("^grok-bot$", { workspace = "9 silent" })
o.window("^hypr-computer-view$", { workspace = "10 silent" })

-- Open the main apps on their home workspaces without switching the current one.
o.window("^google-chrome$", { workspace = "1 silent" })
o.window("^amp-desktop$", { workspace = "2 silent" })
o.window("^chrome-discord\\.com__channels_@me-Default$", { workspace = "4 silent" })

-- Reserve the GPU for Rocket League whenever the game is running.
o.launch_on_start("/home/edmundmiller/.local/bin/rocket-league-lmstudio-guard")

-- Launch at login only between 17:00 and 22:00 Central, with Steam update retries.
o.launch_on_start("/home/edmundmiller/.local/bin/rocket-league-autostart --auto")
