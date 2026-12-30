---
purpose: Install and operate Anomaly Spaceman with the former BSPWM workspace conventions.
applies_to: MacTraitor-Pro and Seqeratop on Apple silicon, macOS 15 or later.
entrypoint: modules/desktop/apps/spaceman.nix
verification: spaceman config-check config/spaceman/config.toml
update_when: Spaceman packaging, startup, workspace rules, or supported shortcuts change.
---

# Spaceman on the Macs

Both hosts enable `modules.desktop.apps.spaceman`. The package pins Anomaly's
signed, notarized release and exposes the `spaceman` CLI. Home Manager copies
the app to `~/Applications/Home Manager Apps/Spaceman.app`. A one-shot LaunchAgent
opens it at login without reconciling or removing other login items.
Do not install Homebrew's `spaceman` cask. It is an unrelated Spaces indicator.
The package pins [Blood Spaceman](https://anoma.ly/spaceman/blood/) `0.4.0-beta.1`.
Beta builds stay on the beta channel unless you switch in Settings. Keep
`update_channel = "dev"` for Rust rollback. The TOML parser rejects `"beta"`.

Before activation, run the affected `hey check` paths and `hey check --platform
darwin` on the exact candidate. Apply the requested change with `hey re` on each
target Mac without another approval. Quit any other window manager before opening Spaceman.
Open the copied app, finish its setup tour, grant Accessibility when prompted,
and press `Start Tiling`. macOS requires this grant on each machine; Nix cannot
grant it. Leave the app's own Launch at Login toggle off, since launchd owns startup.

## BSPWM conventions

Spaceman tiles automatically. The managed `[shortcuts]` modifier is
Control+Option+Command, called Hyper in Spaceman. It excludes Shift so adding
Shift selects move actions. Ordinary Command shortcuts remain available to Mac
applications.

| Action                               | Shortcut                            |
| ------------------------------------ | ----------------------------------- |
| Focus left/down/up/right             | Hyper+H/J/K/L                       |
| Move or nest tile left/down/up/right | Hyper+Shift+H/J/K/L                 |
| Switch workspace 1 through 10        | Hyper+1 through Hyper+0             |
| Send window without following        | Hyper+Shift+1 through Hyper+Shift+0 |
| Previous workspace                   | Hyper+Tab                           |
| Next tiled window                    | Hyper+`                             |
| Flip root split                      | Hyper+/                             |
| Shrink/grow focused tile             | Hyper+- / Hyper+=                   |
| Workspace-wide fullscreen layout     | Hyper+Shift+F                       |

On the ErgoDox, hold the Hyper key between Alt and Command, or the Caps
Lock-position key, which is Escape on tap and Hyper on hold. Holding the
left-thumb Layer 1 key also puts workspaces 1 through 5 on A, S, D, F and G,
and the lower key of the right inner column sends Hyper+Tab
([config/ergodox/README.md](../../config/ergodox/README.md)).

Three-finger horizontal swipes switch Spaceman workspaces through
`labs.swipe_switch`. Managed macOS trackpad preferences reserve native Spaces
switching for four fingers and disable three-finger dragging. The configuration
sets `pause_on_builtin_display = false`, so the built-in display does not
automatically pause Spaceman. Keep the running app paused until configuration
is complete; workspace gestures do not act while paused.

All ten workspaces use the main display with 8-point gaps. By default, only
the first window goes to its assigned workspace. Later windows open where
you're working. Rules with `windows = "all"` route every new window via
`labs.route_all_windows`.

| Hyper + | Workspace    | First window only             | Every window             |
| ------- | ------------ | ----------------------------- | ------------------------ |
| 1       | Browse       | Helium, Chrome, Ladybird      |                          |
| 2       | Agents       | Amp Desktop, Pi Roam, T3 Code |                          |
| 3       | Develop      | Rex, Zed                      |                          |
| 4       | Communicate  |                               | Slack, Messages, Legcord |
| 5       | Plan         |                               | Things, Griply, Linear   |
| 6       | Write        | Notion, Notes, Granola        |                          |
| 7       | Inbox        |                               | Crypt, Crypt Test, Avec  |
| 8       | Media        | Photos                        | Spotify, Bloodify        |
| 9       | Other agents | Grok Bot, Buzz                |                          |
| 0       | Spare        |                               |                          |

Finder, Device Hub, TestFlight, Karabiner-Elements Settings, Hex, 1Password,
Problem Reporter and Rex Voice float so they don't split the current tiles.
System Settings, mpv, VLC, Cloudflare WARP, Zoom and the Google Meet web app
also float.

This is not exact BSPWM parity. The pinned beta supports the configurable
shortcut modifier above. Fullscreen Layout applies to the workspace, not a single
BSPWM node. Move/nest is not guaranteed to be the old swap operation.

## Omarchy concepts on macOS

Keep native Command+C/V/X for copy, paste and cut. Do not bind plain Command+O,
Command+G or Command+Comma globally, since applications own those shortcuts.
Both hosts enable the shared Raycast module as well as Spaceman. Raycast's
command hotkeys live in its encrypted database, not the managed defaults.

| Concept                  | Mac action                                                                                                                    | Configuration status                                                            |
| ------------------------ | ----------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------- |
| Pop-and-pin              | Hyper+O floats and pins the focused window across its display's Spaceman workspaces; press again to unpin                     | Managed in `[shortcuts.bindings]`                                               |
| Float / retile           | Hyper+Shift+Space                                                                                                             | Existing Spaceman default, unchanged                                            |
| Clipboard history        | Command+Space, then `Clipboard History` in Raycast                                                                            | Built-in Raycast command; optional direct hotkey below                          |
| Region OCR               | Control+Shift+Command+4 copies a selected region; Raycast Clipboard History offers `Copy Text from Image` in its action panel | Native capture plus Raycast's on-device OCR, not a one-chord region OCR command |
| Notification center      | Fn+N, also called Globe+N                                                                                                     | Native macOS shortcut; does not take Command+Comma                              |
| Notification suppression | Control Center > Focus > Do Not Disturb                                                                                       | Native macOS control, not notification dismissal                                |

For direct clipboard access, assign Hyper+V to `Clipboard History` in Raycast
Settings > Shortcuts on each Mac. Nix does not write the encrypted database.
This is a suggested binding until configured in that app, not a managed shortcut.
Raycast needs Accessibility to paste into other apps. Native region capture needs
Screen Recording permission for the invoking app when macOS requests it.
Do not change clipboard retention or excluded applications as part of shortcut setup.

The pinned Spaceman build has no Hyprland-style tab groups, directional group
join, group-only cycle, or named save/restore-width slots. Application-native
tabs remain application-specific. Hyper+backtick cycles workspace windows, not
tabs in a group. Hyper+- / Hyper+= adjusts tile size; `spaceman ctl resize width
POINTS` sets a width, but neither saves a width for later restoration. Leave
grouping and width-slot chords unbound rather than pretending these are equivalent.
Spaceman's pin is display-local and a second press unpins without promising a
return to tiling; use the existing float/retile shortcut when needed. Spaceman
shortcuts only register while automatic tiling is enabled.

## Configuration and recovery

Edit `config/spaceman/config.toml` and rebuild. The deployed file is Nix-owned;
do not edit rules through Spaceman Settings. Package updates belong in
`packages/spaceman/default.nix`; a rebuild restores the pinned version even if
the copied app has updated itself.

When a rebuild replaces the managed app (a package update, or restoring the
pinned version after a self-update) while that copy is running, activation pauses
and quits it before `copyApps` and reopens it afterwards. A hand-installed
Anomaly Spaceman in `/Applications` or `~/Applications` is quit the same way
and moved to the Trash, and the managed copy opens in its place. If an agent is
still running after 30 seconds, activation stops before replacing anything; quit
it manually and rebuild.

Check the running agent with `spaceman ctl status`. Use `spaceman ctl pause`
before stopping it, or `spaceman ctl quit`, so it restores parked windows.
After a crash, reopen the same app and allow recovery. Never delete
`~/Library/Application Support/Spaceman/parked-windows.json` before confirming
restoration.
