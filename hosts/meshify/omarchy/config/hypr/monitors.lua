-- Scale, resolution and arrangement are set from the monitor panel in the top
-- bar, as are refresh rate and rotation, and saved for each monitor in
-- ~/.local/state/omarchy/monitors/settings. This file is for what the panel
-- doesn't cover, and it loads after Omarchy's defaults. A choice made in the
-- panel still wins for that monitor, unless the panel's choices are switched
-- off below.
--
-- See https://wiki.hypr.land/Configuring/Basics/Monitors/
-- List current monitors and supported resolutions with: hyprctl monitors all

-- Ignore the monitor panel's saved choices, so this file alone sets every
-- monitor, such as to keep the same setup in your dotfiles across machines.
-- The panel's changes then last only until Hyprland reloads. With the panel
-- off, match a monitor by its description rather than the port it's in:
-- hl.monitor({ output = "desc:Dell Inc. DELL U2723QE", mode = "preferred", position = "auto", scale = 1.5 })
-- omarchy_monitor_panel_settings = false

-- Scale every monitor without a choice of its own (Omarchy picks "auto").
-- hl.monitor({ output = "", mode = "preferred", position = "auto", scale = 1.6 })

-- GTK and XWayland scale, a whole number (Omarchy sets 2 until a scale is
-- chosen in the panel, then follows the lowest monitor scale).
-- hl.env("GDK_SCALE", "1")

-- Keep a monitor off, such as the phantom output an Apple 6K XDR can show.
-- hl.monitor({ output = "DP-3", disabled = true })

-- Run a mode the panel doesn't offer: a resolution below 1080p or of another
-- shape, a fast rate at a resolution other than the current one, or a scale
-- outside its presets.
-- hl.monitor({ output = "DP-2", mode = "2560x1440@144", position = "auto", scale = 1.5 })

-- 10-bit color.
-- hl.monitor({ output = "DP-2", mode = "preferred", position = "auto", scale = 1, bitdepth = 10 })

-- Variable refresh rate (Omarchy defaults to 2 = fullscreen only; 0 = off, 1 = always, 3 = fullscreen games/video).
hl.config({ misc = { vrr = 2 } })

-- Kept from your earlier monitors.lua, which is saved as monitors.lua.bak.1796162764.
-- ASUS XG32UCWMG: pin the native 4K@240 mode. 240 needs DSC, which the monitor's
-- OSD had off since October 2026, when disabling it fixed a black screen
-- through the Mac's CalDigit TS5 dock (mactraitorpro) — a dock-mediated
-- problem that does not apply to Meshify's direct DisplayPort link. DSC
-- went back on in December 2026 and the mode list exposed 240 again, so
-- the pin is real here. If DSC ever goes off again for the Mac, the link
-- tops out at 4K@120 and this pin must drop to 120 at the same time.
local omarchy_gdk_scale = 1

hl.env("GDK_SCALE", tostring(omarchy_gdk_scale))
hl.monitor({ output = "DP-3", mode = "3840x2160@240", position = "0x0", scale = 2 })
-- LG Ultra HD: match the Mac's portrait layout to the right of the ASUS.
hl.monitor({ output = "HDMI-A-1", mode = "3840x2160@60", position = "1920x0", scale = 2, transform = 3, vrr = 0 })

local gaming = false
local restore_lg = false

local function sync_games()
  local playing = false
  for _, window in ipairs(hl.get_windows()) do
    if o.has_tag(window, "game") then
      playing = true
      break
    end
  end

  -- Only change the layout at session boundaries, so a manual override sticks.
  if playing == gaming then return end
  gaming = playing
  if gaming then
    restore_lg = hl.get_monitor("DP-3") ~= nil and hl.get_monitor("HDMI-A-1") ~= nil
  end
  if restore_lg then
    hl.monitor({ output = "HDMI-A-1", disabled = gaming })
    if gaming then
      hl.exec_cmd("omarchy osd -i display -m 'Super+Ctrl+G → LG on' -d 4000")
    end
  end
end

-- Let window rules settle and avoid flashing the LG between splash and game.
local function schedule_sync()
  hl.timer(sync_games, { type = "oneshot", timeout = 500 })
end

hl.on("window.open", schedule_sync)
hl.on("window.destroy", schedule_sync)
hl.on("config.reloaded", schedule_sync)

-- Boost can renegotiate DisplayPort without a usable hotplug event. Check
-- compositor state only; leave DDC alone at 4K and while the panel sleeps.
local last_asus_width, retry_ticks = nil, 0
hl.timer(function()
  local panel = hl.get_monitor("DP-3")
  if not panel or not panel.dpms_status then return end
  local width = panel.width
  if width ~= last_asus_width then retry_ticks = 0 end
  if width == 1920 and retry_ticks > 0 then
    retry_ticks = retry_ticks - 1
  elseif width == 1920 or (width == 3840 and last_asus_width ~= 3840) then
    -- Observing native mode also clears a previous manual Boost override.
    hl.exec_cmd("$HOME/.config/dotfiles/bin/hey.d/asus boost recover")
    retry_ticks = 5
  end
  last_asus_width = width
end, { type = "repeat", timeout = 5000 })

hl.on("monitor.removed", function(monitor)
  if monitor.name == "DP-3" then
    hl.timer(function()
      hl.monitor({ output = "HDMI-A-1", disabled = false })
    end, { type = "oneshot", timeout = 1 })
  end
end)

local function toggle_lg()
  if hl.get_monitor("DP-3") then
    hl.monitor({ output = "HDMI-A-1", disabled = hl.get_monitor("HDMI-A-1") ~= nil })
  end
end

return { toggle_lg = toggle_lg }
