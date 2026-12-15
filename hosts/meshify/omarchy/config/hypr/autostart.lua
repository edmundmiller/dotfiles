-- Extra autostart processes migrated from the pre-Quattro config.

-- Add a suspend-only idle listener alongside Omarchy's Quickshell lock timers.
o.launch_on_start("hypridle -q")

-- Warm the display from sunset to sunrise using meshify's home coordinates.
o.launch_on_start("wlsunset -l 33.1 -L -96.8 -t 4000 -T 6500")

-- Steam controller input bypasses Hyprland's idle monitor. Inhibit idle while
-- any Steam game is fullscreen so controller-driven play stays uninterrupted.
o.window("steam_app_.*", { idle_inhibit = "fullscreen" })

-- Keep BakkesMod's Proton windows, including its untitled status window, out of
-- the active gaming workspaces and prevent them from stealing focus.
o.window({ class = "^steam_proton$", xwayland = true }, {
  workspace = "10 silent",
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
o.window("^steam_app_252950$", { workspace = "5 silent" })

-- Reserve the GPU for Rocket League whenever the game is running.
o.launch_on_start("/home/edmundmiller/.local/bin/rocket-league-lmstudio-guard")

-- Launch at login only between 17:00 and 22:00 Central, with Steam update retries.
o.launch_on_start("/home/edmundmiller/.local/bin/rocket-league-autostart --auto")
