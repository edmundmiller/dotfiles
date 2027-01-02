---
purpose: Operate and recover meshify's rigorously reproducible Omarchy state.
applies_to: Restoring, checking, snapshotting, or updating Omarchy on meshify.
entrypoint: Run `./manage check`, then use the matching `manage` subcommand.
verification: Run the temporary-home drill and a full live `./manage check`.
update_when: State ownership, dependencies, plugins, secrets, restore behavior, or known recovery hazards change.
---

# Meshify Omarchy recovery

This directory is the source of truth for meshify's user-owned Omarchy state.
Omarchy continues to own its packaged defaults under `/usr/share/omarchy/`.
ADR 0011 defines the recovery boundary.

## Bouncer on X

`./manage restore` runs `./setup-bouncer restore` unless `--no-system` is set.
Use the latter script alone to repair Bouncer without applying other desktop
changes. On an Omarchy host with standalone Home Manager, importing
`./bouncer.nix` runs the same installer at activation. Meshify uses `manage`
directly. Both routes require the Arch packages in `manifest.json`.

The installer clones the pinned fork if absent and builds the browser files
without running the fork's `install.sh`, which starts Qwen. It refuses a
different checkout revision or source edits except `meshify/filters.txt`.
`./manage check` verifies the unpacked files, both native registrations and
that neither model service is active or enabled.

In `chrome://extensions` enable Developer mode and load unpacked from
`~/src/personal/bouncer/meshify/build`. Moving it changes the authorized ID.
Reload the extension after rebuilding. Edit `meshify/filters.txt` in the
checkout and refresh X to reclassify. Keep personal rules out of commits.
The native host appends plaintext posts to `~/.local/share/bouncer/posts.sqlite3`;
neither restore nor snapshot manages this private archive.

Meshify keeps `bouncer-model.service` and `nemotron-decision.service` off.
Starting both during login exhausted the GPU's 8 GiB and coincided with a
frozen desktop (dotfiles-m330). `./manage restore` stops and disables both
without deleting weights. `./setup-nemotron-decision` only prepares files.
The judge preference still selects cached verdicts. Without a running judge,
Bouncer shows uncached posts and retries on the next visit.

## TinyType offline autocorrect

Click **Tt** beside the keyboard layout to start or stop TinyType, then focus
a plain single-line field. The user service starts only on demand and stops
with the graphical session. A dim icon means paused. **T!** means the service
failed; check `journalctl --user -u tinytype.service` and click to retry.

Try typing `I did not recieve it.` in a GTK entry and pause for a second.
TinyType marks the corrected word with the current Omarchy accent and shows
the change in a dark, click-through chip. It reads `colors.toml` on each edit
and uses the darker of the theme's background and foreground for the chip.
The two words stay in memory, outside shell IPC.
Right-click **Tt** before moving the caret or changing focus to undo and
ignore that spelling until stopped. The mark follows the restored word.
Typing, moving the caret or moving the word dismisses the overlay, which
otherwise fades after four seconds. Without reliable word coordinates,
only the chip appears. The plugin only checks short additions
at the end of an entry after a word boundary. It skips password roles,
selections, multiline editors and apps without writable AT-SPI text. It skips
fixes that would grow the field because length limits can truncate text. It
depends on apps reporting roles correctly. AT-SPI replaces the entire entry
after rechecking focus, text and caret; the check and write are separate calls.
There is no keyboard capture, clipboard fallback or persistent text history.

`manage restore` installs the shared `packages/tinytype/engine` worker and
locked npm dependencies under `~/.local/share/tinytype`, downloading and
verifying the pinned models during setup. `--no-system` skips this step.
The runtime service allows Unix sockets only. `manage check` compares the
engine sources and model hashes. Stop and restart TinyType after an update.

## Native floating titlebars

Meshify targets Omarchy 4.6 RC using its native
[`workspace-modes.lua`](https://github.com/basecamp/omarchy/blob/v4.6.0-rc2/default/hypr/workspace-modes.lua)
and `omarchy-hyprland-titlebars` package. Floating windows get a 30-pixel,
theme-colored titlebar with an app icon on the left and minimize, maximize,
tile, and close buttons on the right. Tiled and fullscreen windows stay
titlebar-free. `Super+T` floats or tiles a window without changing the
workspace's layout. Chromium keeps its own frame unless **Use system title bar
and borders** is enabled; picture-in-picture and HUD overlays remain bare.

The plugin resolves icons from desktop entries, including
`X-Omarchy-Titlebar-Icon` when supplied. Herdr Desktop supplies its ram icon;
the pinned `herdr` CLI package alone supplies no desktop entry or icon.
An app without a resolvable icon has a blank titlebar instead of an invented one.
No local titlebar renderer, icon copy, or Hyprland rule override is needed.
The library-only package has no `command` in the manifest; restore and check
still require it to be installed. Keep it on the same repository channel as
Hyprland because its binary must match the compositor's ABI.

Use Omarchy's **RC**, not edge or dev, channel. From an unlocked Meshify desktop
session, switch with `omarchy channel set rc`. The channel switch runs the full
updater and migrations; do not replace it with a partial `pacman -S` upgrade.
The declared target is `4.6.0rc3-1`, with titlebars `0.7.4-1` and Hyprland
`0.57.2-12`. The manifest's version
is a recovery compatibility target, not evidence of live deployment. Recheck
the repository versions before updating; a newer RC needs a reviewed manifest
update rather than silently accepting version drift.

After upgrading, start a fresh desktop session if the compositor changed,
then verify:

```bash
omarchy channel current
omarchy version
pacman -Q hyprland omarchy-hyprland-titlebars
hyprctl version
hyprctl plugin list
hyprctl getoption plugin:hyprbars:bar_app_icon
hyprctl getoption plugin:hyprbars:bar_title_enabled
hyprctl configerrors
```

Expect channel `rc`, the manifest's Omarchy version, the titlebar plugin loaded,
app icons on, window-title text off, and no configuration errors. Open Herdr Desktop
on a tiled workspace, press `Super+T`, and check its icon and four buttons.
Tile it again and confirm the entire titlebar disappears. Also check a floating
dialog, fullscreen, button hover, dragging, and a theme change.

### Delivery state on Meshify, 2026-12-01

The prepared patch was checksum-verified and applied cleanly to the runner
worktree at `c1b17fd212aec01998da5b18bd47d645b4f06ab6`. After the owner completed
the supported RC upgrade and reboot, live checks confirmed:

- Channel `rc`, Omarchy `4.6.0rc2-1`, titlebars `0.7.2-2`, and Hyprland
  `0.57.2-12`. The running compositor is also `0.57.2`, commit
  `11cbc6c577b84ffb1edf4df3fc5b6128c3ae6947`, not the previous session's binary.
- The native `hyprbars` plugin is loaded, `bar_app_icon` is true,
  `bar_title_enabled` is false, and `hyprctl configerrors` is empty.
- `omarchy migrate --pending` prints nothing and exits 1, which means there are
  no pending migrations. Pacman's journal records completed upgrade transactions.

No additional titlebar activation or local rendering override was needed.
Verification used the unlocked physical Hyprland session on `wayland-1`, output
`DP-3` at 3840 by 2160 with scale 2, not a runner virtual desktop.

Safe terminal windows on temporary workspace 90 verified floating titlebars,
tiled windows with no titlebar, and true fullscreen with neither titlebar nor
desktop panel. Actual pointer input verified hover, dragging, maximize,
minimize to `special:minimized`, tile, and close. The Super+T session key chord
returned the tiled window to floating. Maximize retains its titlebar; true
fullscreen does not. Client-state assertions accompany the interaction capture.

The actual Herdr Desktop executable was launched separately and floated on
workspace 91. Its native bar showed the ram icon and four controls without
title text. Only its titlebar was captured, excluding application content.
Its launcher is `~/.local/share/applications/herdr-app.desktop`, with
`Icon=herdr-app` and the SVG under
`~/.local/share/icons/hicolor/scalable/apps/herdr-app.svg`.

Switching to Catppuccin Latte changed the titlebar from Catppuccin's `#313244`
to `#dce0e8`, matching each theme's `lighter_background`. Both rendered states
were inspected. Catppuccin, its original `3-blue-eye.webp` background, notification
do-not-disturb setting, and workspace 1 were restored. Test windows were closed.

The inspected evidence is under `.amp/in/artifacts/native-titlebars/` in this
worktree: `floating.png`, `tiled.png`, `fullscreen.png`, `hover.png`,
`theme-latte-final.png`, `herdr-titlebar.png`, `titlebar-interactions.mp4`, and
`interactions.log`. Screenshots and the entire 16-second final recording were
checked for private content. Discarded recordings were removed.

Rollback evidence is more limited than a restoration trial. The previous boot's
journal records snapshot 22 at 16:05:59 CST, and `/boot/limine.conf` contains its
boot entries. Both recorded boot images match their SHA-256 filenames and Limine
BLAKE2b digests. This snapshot is labeled `4.6.0rc2-1` and was created after the
initial RC package transaction at 15:57, not before the channel switch. The
older snapshot 21 is dated November 16. Neither is a verified exact rollback to
the immediately preceding stable installation. Direct snapshot inspection still
requires authentication, and no restore was attempted.

Run the recovery CLI tests with
`PATH=/usr/bin:/bin /usr/bin/python3 tests/test_meshify_omarchy_manage.py`.
This avoids a mise shim trust error inside the temporary test homes.
Shell syntax, manifest JSON parsing, and `git diff --check` pass. The repository
validation route, `mise run check` on the four changed files, cannot complete
because Nix is absent on Meshify; the prepared patch passed that route in the orb.

## Supported interface

```bash
cd ~/.config/dotfiles/hosts/meshify/omarchy
./manage restore
./manage check
./manage snapshot
./manage outdated
./manage update
```

- `restore` installs the declared files, exact plugin revisions, packages,
  plugin setup, private state, and keyring entries. It is idempotent and ends
  with `check`.
- `check` is read-only. It detects file and mode drift, unknown active paths,
  package or command gaps, plugin drift, disabled plugins, service failures,
  missing private state, keyring absence, Omarchy incompatibility, shell
  availability, and Hyprland errors.
- `snapshot` copies only allowlisted non-secret files from the live home into
  Git. It refuses to run while an active path is unclassified.
- `outdated` compares every pinned Git revision with the upstream default branch
  without touching live checkouts. `omarchy-plugin-updates.timer` runs it every
  Monday at 10:00 local time and notifies the desktop of changes or unreachable
  sources. See `journalctl --user -u omarchy-plugin-updates.service` for details.
- `update` shows each diff and asks before advancing a pin. Run it from an
  unlocked terminal. It refuses dirty checkouts and non-fast-forward changes,
  validates each plugin, and restarts the shell after accepted changes. It does
  not restore other settings. Commit the reviewed `plugins.lock.json` afterward.
  Package-managed plugins such as Pods and Voxtype follow system updates.

Mutating commands use a host-local lock. Changed live files are backed up under
`~/.local/state/meshify-omarchy/backups/`. Interrupted secret reads are bounded
and their protected temporary files are removed on the next restore.

Useful options:

```text
--home PATH   target another home directory
--no-system   skip host packages, services, shell IPC, and Hyprland operations
--no-secrets  do not read 1Password or inspect the system keyring
--yes         confirm reviewed plugin updates non-interactively
```

## Tailscale

On a fresh install, start and enable `tailscaled`, sign in to the tailnet,
and set the local operator with `sudo tailscale set --operator="$USER"`.
Rerun `./manage restore` after enrollment. It sets `--accept-routes=false`
without changing other preferences. Meshify ignores all advertised subnet
routes because the NUC advertises `192.168.1.0/24` over Meshify's own LAN.

`./manage check` requires `RouteAll` to be false. Both commands skip Tailscale
with `--no-system`. Verify `ip route get 192.168.1.60` and `ip route get
192.168.1.241` both show `dev enp5s0`.

## iPhone remote unlock

With Tailscale connected, open [Unlock Meshify](https://meshify.cinnamon-rooster.ts.net:7443/display/DP-3).
The link selects the ASUS display. Once you see the lock screen, tap the
keyboard icon, type the desktop password and tap **Enter** on TailRemote's
toolbar. Close the tab when the desktop unlocks. If the display changes,
use the [display picker](https://meshify.cinnamon-rooster.ts.net:7443/).

For one-tap access, create an iPhone shortcut named **Unlock Meshify** with
one **Open URLs** action pointing to `https://meshify.cinnamon-rooster.ts.net:7443/display/DP-3`.
Choose **Add to Home Screen** in Shortcuts. Save only the URL, never the
password. TailRemote's own web app starts at `/` instead of the display link.

`tailremote-access.service` starts the loopback-only TailRemote host with
`--no-serve`. Tailscale Serve forwards HTTPS port 7443 to the loopback identity
gate on 7444. The gate accepts exactly one Serve-supplied identity header for
`edmundmiller@github`. Other users, missing or duplicate identities and tagged
devices cannot connect. There is no Funnel listener. Never expose either
loopback listener directly or point Serve at TailRemote's backend on 7442.
`meshify-remote-wake` retries the host's DPMS wake once when needed.

`manage restore` runs `setup-remote-access restore` to build TailRemote 2.2.0
from pinned commit `eaa6c5c97b4585b0eebc2dea0cb643da87209446` with
`patches/tailremote-mobile-text.patch`. The patch turns mobile text into
Wayland key events, preserves ordinary keys after text entry, and adds the
Enter button. Setup tests the native host and web client before installation.
`manage check` verifies the installed hashes and build inputs without a
network request. Upstream app updates replace local patches and cause check
to fail. Run restore and restart both TailRemote user services after rebuilding
an existing installation. The prior binary stays in
`~/.local/state/tailremote/tailremote.previous`. Host settings and private state
remain outside Git. `--no-system` skips builds and service changes.

The custom VNC fallback is retired. Restore stops and disables
`meshify-phone-lock.service`, then removes its unit, helper, helper backup and
dedicated WayVNC installation. Check reports any surviving files or enabled
service. This removal does not affect TailRemote's display-wake helper.

The managed Steam keyboard guard closes a stuck host keyboard only during
Remote Play with a game focused and the desktop unlocked. Restore also removes
only standalone X's `SHOW_KEYBOARD` binding from Steam's desktop layout,
preserving gamepad X and other controls. Check detects a Steam update that
restores the binding. Restart Steam after that repair to reload its layout.

## Sources of truth

- `manifest.json` declares file mappings and modes, packages, services, private
  state, manual recovery gates, the tested Omarchy version, and inventory
  classifications. Services default to enabled; `enabled: false` stops and
  disables retired units without deleting their files or data. Check reports
  them if they become active or enabled again.
- `plugins.lock.json` declares plugin IDs, URLs, exact commits, enablement, and
  trusted setup adapters.
- `config/` and `local/` contain safe desired state.
- The 1Password item described below owns private files and credentials.
- `/usr/share/omarchy/` owns stock branding, extension templates, sample hooks,
  and packaged defaults.

Third-party plugin checkouts, build output, logs, backups, lock files, and
session state are generated and intentionally excluded from Git. Local plugin
clones under `config/omarchy/plugins/` are declared source files, not external
repositories. AirPods hardware pairing is a documented human recovery gate
rather than exported secret material.

`manage restore` builds the Agents and Tailscale panels from the installed
Omarchy shell and the patches in this directory. `manage check` compares both
trees, including bundled icons, and checks that the shell enables them.
`--no-system` still builds and compares the files without shell IPC. If the
stock sources are missing, it uses the built-in widget IDs in the restored
layout and warns. Restore again on Meshify to get the custom panels.

## Launcher removal safeguards

The `edmundmiller.menu` and `edmundmiller.dock` plugins are user-owned clones
of Omarchy `4.6.0rc2-1` built-ins. The menu drops `remove` and `remove.*` entries
from both default and user menu sources before navigation, search, or action
selection. Both app launchers omit their uninstall buttons, context actions,
Delete shortcuts, and confirmation handlers. Opening apps and pinning or
unpinning them still work. Terminal removal commands remain available.

The dock clone loads the packaged app library and watches the user and default
dock configuration files because local service plugins do not receive those
objects through the scoped shell API. Review these dependencies when upgrading
Omarchy. Do not replace the clones with stock files without reapplying and
testing the safeguards.

`manifest.json` restores every clone file before `shell.json` selects the
clones and disables the stock menu and dock. The hidden
`omarchy-agent-amp.desktop` override removes only Amp's terminal launcher.
Amp Desktop and the `amp` CLI remain installed and usable. No package-owned
files under `/usr/share/omarchy/` are modified.

Verify with `python3 tests/test_meshify_omarchy_manage.py` from the repository
root. In the live launcher, search for Amp and press Delete, then right-click
its tile. There should be no uninstall action or confirmation. The Omarchy menu
should offer no Remove branch or removal search results. Reloading the shell
with `omarchy restart shell` may be needed after restoring changed QML files.

## Window-management shortcuts

`config/hypr/bindings.lua` supports the former sxhkd Super bindings and
Spaceman's Hyper modifier, Ctrl+Alt+Super without Shift. In this table, Mod
means either Super or Hyper. The stock launcher and application shortcuts stay
available unless listed as replaced below.

| Action                               | Shortcut                                    |
| ------------------------------------ | ------------------------------------------- |
| Focus left/down/up/right             | Mod+H/J/K/L                                 |
| Swap left/down/up/right              | Mod+Shift+H/J/K/L                           |
| Focus workspace 1 through 10         | Mod+1 through Mod+0                         |
| Send window without following        | Mod+Shift+1 through Mod+Shift+0             |
| Previous workspace on this monitor   | Mod+Tab                                     |
| Toggle floating                      | Mod+F                                       |
| Toggle split direction               | Mod+/                                       |
| Shrink/grow width by 40 pixels       | Mod+- / Mod+=                               |
| Toggle scratchpad                    | Mod+Backslash or Super+Grave                |
| Send to scratchpad without following | Mod+Shift+Backslash or Super+Shift+Grave    |
| Next window                          | Hyper+Grave                                 |
| True fullscreen                      | Super+Ctrl+F                                |
| Toggle the LG display                | Super+Ctrl+G or Super+F11                   |
| Maximize while keeping the bar       | Hyper+Shift+F                               |
| Cycle workspace layout               | Super+T                                     |
| Grow width/height by 40 pixels       | Super+Left/Right or Super+Up/Down           |
| Shrink width/height by 40 pixels     | Super+Ctrl+Left/Right or Super+Ctrl+Up/Down |
| Move floating window by 40 pixels    | Super+Shift+Arrow                           |

Workspace numbers apply to the focused monitor. Super+Ctrl+Shift+Right sends
a window to the LG; Super+Ctrl+Shift+Left brings it back. The bar stays on
the ASUS. Omarchy handles moving and restoring workspaces.

When both displays are active, the first window Omarchy tags as a game
disables the LG. Switching workspaces or alt-tabbing leaves it off. Closing
the last game restores it. Use Super+Ctrl+G to bring it back during a game.

Hyprland swaps tiles rather than nesting them like Spaceman, resizes dimensions rather than a
specific BSPWM edge, and maximizes one window rather than enabling Spaceman's
workspace-wide fullscreen layout. BSPWM preselection and its old helper
scripts are not restored.

These overrides replace Omarchy's Super+J split toggle, Super+K keybinding
menu, Super+L layout cycle, Super+T float toggle, Super+F fullscreen,
Super+Ctrl+F tiled fullscreen, Super+/ scaling, Super+Tab next workspace,
Super+Grave Quake console, and the stock arrow focus/swap/group-focus actions.
Hyper+F replaces the full-screen desktop toggle. Super+Shift+number no longer
follows the sent window. Super+Shift+F still opens the file manager,
Super+Q still closes windows, and Super+Space still opens the launcher.
The keybinding menu remains available through `omarchy menu keybindings`.

## Herdr version lock

`manifest.json` pins Herdr with a `manager: archive` entry containing its exact
package version, RC download URL, and SHA-256 checksum. Restore verifies both
bytes and package identity before `pacman -U`; check detects version drift.
Neither operation changes `/etc/pacman.conf` or opts other packages into edge.

Run `./manage restore --no-secrets` to apply this lock and
`./manage check --no-secrets` to check it. `--no-system` skips package
installation and checks. Restore never restarts Herdr sessions.

Keep the package archive in a backup if long-term recovery must survive
upstream removal. This lock is not an offline build guarantee.

Updates are intentional, not automatic edge tracking. After updating a package,
record its version, URL, and checksum together, then run check.
Normal system upgrades can cause reported drift;
`./manage update` only advances plugin locks, not these application locks.

## Ladybird

Meshify uses the AUR `ladybird-bin` package instead of Ladybird's recommended
Flatpak. It repackages the official signed Ubuntu alpha binary; the AUR package
is community-maintained. Install it with `omarchy pkg aur add ladybird-bin`.
The manifest declares it so `./manage restore` reinstalls it and
`./manage check` checks the package and `ladybird` command. Updates follow the
AUR package rather than Ladybird's Flatpak channel.

Ladybird is an alpha; upstream does not yet promise security. Avoid relying on
it for sensitive browsing.

## Focused recovery guides

- [Fortnite, Secure Boot, and Easy Anti-Cheat](docs/fortnite-secure-boot.md):
  records the working RC3 setup, systemd-boot migration, ASUS key enrollment
  and enforcement, signed NVIDIA modules, Epic/Proton/EAC installation, and
  verified gameplay. Firmware and game setup remain outside `manage restore`.
- [Bluetooth and AirPods](docs/bluetooth-airpods.md): read when the adapter or
  bar state disagrees, pairing stalls, audio routing is wrong, or Pods does
  not follow a device switch.
- [Plugin reloads while locked](docs/plugin-reload-lock-crash.md): read before
  Omapods builds, plugin updates, or other writes under the watched local plugin
  directory.
- [Lock screen after resume](docs/lock-screen-resume-rendering.md): read when
  typing appears to require a click after suspend; records the rendering-stall
  evidence, unverified workaround, and upstream repaint fix.
- [Agent-assisted plugin log watch](docs/plugin-log-watch.md): read when changing
  monitored plugins, Pi triage, actionable notifications, or repair authority.

## Idle display policy

Leave **Stay Awake** off (`omarchy toggle idle allow-idle`). Omarchy starts the
screensaver after 150 seconds and locks after 300. Lock Screen Explorer should
power down the OLED 30 seconds later. After **15 minutes without input**, Hypridle
checks for work every minute until it can suspend or input resumes. A running
local orb counts even if its CPU is idle. The provider, paused orbs and an open
Steam library don't count. Run `zzz` to suspend manually. It skips the idle
checks but still respects systemd sleep inhibitors.

Run `timeout 12s ~/.local/bin/meshify-idle-check` to see the first blocker
without suspending. The check requires a secure lock, honors inhibitors and
looks for runner jobs, recent Amp turns (five minutes), games, SSH, Remote Play,
media, capture, common build/backup tools and CPU, GPU, disk or network activity.
It checks playback for digital silence in memory because Chrome can leave an
empty stream open. Failed checks defer sleep. Quiet jobs can escape detection;
wrap those in `systemd-inhibit --what=idle:sleep --mode=block COMMAND`.

`journalctl -t meshify-idle --since yesterday` shows the first blocker on
each automatic check, probe errors, timeouts and `ready for suspend`. Manual
checks don't write to that log. A ready result only means the check passed.
Confirm actual sleep and wake times with `journalctl -k -g 'PM: suspend'`.
No entries means the check didn't run, for example when input reset the timer
or an idle inhibitor prevented Hypridle from reaching the timeout.

### Independent standby watchdog

`meshify-standby.service` observes Wayland input even when an app inhibits
idle. It records no keystrokes or window titles. After 150 seconds without
input it samples work once a minute, independently of Hypridle. Only Hypridle
can request automatic suspend. The watchdog never bypasses an inhibitor.

Read `cat "$XDG_RUNTIME_DIR/meshify-standby.json"` for the latest sample or
`journalctl --user -u meshify-standby --since today` for idle observations.
Recent input, manual Stay Awake and detected work suppress alerts. A quiet
desktop can still show a blocking application, Wayland window class, system
inhibitor or missing lock. A failed check reports an error or a stale sample.

The NUC reads this snapshot over the pinned SSH connection every five minutes.
After 30 continuous minutes of reachable quiet, stale or failed checks, it
reports an incident to Amp. Check `~/.local/bin/meshify-standby-observer status --json`
on the NUC. Losing contact doesn't prove sleep. The observer checks whether
the kernel's successful suspend counter advanced when Meshify returns.
`wake-meshify` remains an explicit action on the NUC, never part of monitoring.

Keep the [private Amp receiver](https://ampcode.com/threads/T-01a29671-e962-7113-8106-86fdc38da3bf)
pinned and unarchived. [Receiver source](../standby/meshify-alert.ts) is a
recovery copy for that orb only. A replacement needs a new owner thread ID,
webhook and private credential handoff to the NUC. Confirm a test ID in the
receiver ledger: HTTP success alone means Amp queued the event. Tests never
start an investigation or push. Real incidents allow one push attempt per ID;
if delivery is uncertain, check the receiver thread before retrying manually.

### Display blanking

The panel stayed powered for over ten minutes after a secure lock in testing.
At 340 seconds hypridle turns off a still-lit display if the session is securely
locked and blanking is allowed. Display blanking is independent of suspend.
Check for `enabled: true` in idle status, `blankMs: 30000` in lock status,
and one hypridle process:

```bash
omarchy-shell idle status
omarchy-shell lock status
pgrep -a hypridle
```

## Solar night light

`wlsunset` warms the display to 4000K between sunset and sunrise using
meshify's home coordinates, then returns it to 6500K during daylight. It starts
with the Hyprland session from `config/hypr/autostart.lua` and replaces
Hyprsunset, whose profiles support only fixed clock times.

Verify the live process with:

```bash
pgrep -a wlsunset
```

## Lock screen wake window

Lock Screen Explorer replaces the former `edmundmiller.lock` fork. Its exact
revision lives in `plugins.lock.json`; `shell.json` selects the static `classic`
design, a 30-second blanking delay, a one-second wake-input grace period, reduced
motion, and no unlock animation. Both `omarchy.lock` and the old fork are
explicitly disabled so an old installed copy cannot compete for the lock.

Restore leaves any old fork files on disk, disabled. It does not delete live
plugin data. The new settings preserve the intended timeout, but suspend/resume
behavior still requires a test on Meshify. This migration does not establish a
fix for the [recorded resume rendering issue](docs/lock-screen-resume-rendering.md).

Restore clones and validates the locked plugins and completes setup before
copying managed files. It copies `shell.json` last. A failed clone, validation,
or setup therefore leaves the previous shell configuration in place, including
its lock enablement. Already installed packages and plugin checkouts are not
rolled back. Keep the session unlocked throughout restore, as described in the
[plugin reload warning](docs/plugin-reload-lock-crash.md).

Verify the active implementation without locking the session:

```bash
omarchy plugin list --json \
  | jq '.[] | select(.id == "omarchy.lock" or .id == "edmundmiller.lock" or .id == "io.github.sirjul1337.lock-explorer")'
omarchy-shell lock status
```

`lock status` must report `blankMs: 30000`. Preview with
`omarchy-shell lock explore` before an authorized lock/unlock and suspend/resume
trial. Do not install additional PAM methods or a boot screen as part of this
migration.

If the new lock fails, recover from a TTY by disabling
`io.github.sirjul1337.lock-explorer`, explicitly enabling `omarchy.lock`, and
restarting the shell. Upstream warns that removing its plugin alone can leave
the stock lock disabled. This fallback has the stock timeout; restore the
previous Git revision and its managed files if the old 30-second fork is needed.

## Plugin contest additions

Seven winners are pinned in `plugins.lock.json`, with enablement and placement
in `config/omarchy/shell.json`. Their installed revisions can differ from upstream
until an update is reviewed.

| Plugin               | Initial behavior                                                                                                                                                     |
| -------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| omacast              | `Alt+Space`; stock `Super+Space` stays available. Clipboard recording is off in `config/omacast/config.json`.                                                        |
| Omastorm             | Beside the weather widget. Uses the existing weather location; its engine downloads a checksum-pinned release on first use.                                          |
| Infomarchy           | Replaces the stock background service. `Super+D` opens the overlay, `Super+I` toggles desktop cards, `Super+Shift+I` controls privacy.                               |
| Lock Screen Explorer | Replaces the custom lock as described above.                                                                                                                         |
| omalt-tab            | `Alt+Tab`, with the explicit loader for its pinned `hypr/bindings.lua`. The client runs directly from the plugin; no PATH symlink or global plugin loader is needed. |
| Plume                | Left bar, shake-to-find enabled, trails and halos off, hidden over fullscreen windows. Scrolling does not change looks.                                              |
| Omalauncher          | Left bar widget board. The plugin uses its bundled CLI, so the separate AUR application is not needed.                                                               |

The omalt-tab binding loader checks `shell.json` on each Hyprland reload. After
enabling or disabling that plugin, run `hyprctl reload` to install or remove its
Alt+Tab override. A disabled plugin, missing configuration, or invalid JSON
leaves the default Alt+Tab bindings unchanged.

The manifest declares the added dependencies. Restore applies
`config/infomarchy/preferences.json` through the pinned plugin's
`dashboard-state.ts` helper before activating the new shell configuration on
every system restore. `Super+D` shows sessions, usage and GitHub. Infomarchy
shares visibility between the overlay and wallpaper, so the wallpaper cards
are pinned to unused workspace 999. `Super+I` hides or restores both views.
Privacy stays on, Web Mode and alerts stay off, and private history is preserved.
Check reports drift in managed preferences. `--no-system` skips this adapter
and its runtime check. Snapshot copies only the safe preferences file, never
Infomarchy's prompts, viewer credentials, or session history.

`patches/infomarchy-amp.patch` adds Amp to the overlay's session cards. While
open, the overlay runs `amp top --stream-jsonl` under your CLI account. It shows
all working threads in that feed and the three most recently updated idle ones,
including remote threads. Idle does not distinguish completed work from a
question. Click a card to open its thread in Amp Desktop via `amp://open`.
Privacy mode truncates titles to four words. The feed stays in memory and is
excluded from the wallpaper, demo, and web views. Restore and update apply the
patch to the pinned checkout; check accepts only the exact patch as local drift.

For the current home, run restore and check from the desktop session's
environment. Both use its `XDG_STATE_HOME`, falling back to `~/.local/state`.
An explicit `--home` pointing to another home uses that home's `.local/state`
instead, so recovery does not modify the caller's dashboard state.

Plume's interactive settings override its initial shell settings and stay under
`~/.local/state/omarchy-plume/`. Omalauncher keeps user widgets under
`~/.config/omarchy-widgets/`. Neither directory is snapshotted by this module;
review and declare any custom widgets separately before relying on their recovery.
Omastorm caches and binaries, omacast histories, and Infomarchy runtime state
also stay outside Git.

After a future authorized restore, keep the session unlocked, restart the shell
once so services and engine pins are fresh, then run `./manage check`. Exercise
the launcher, Alt release and Escape in the switcher, the widget board, radar,
and shake-to-find before testing the lock. Verify fullscreen Rocket League keeps
normal input and does not show pointer effects. Native rendering and these
interactions cannot be verified by the temporary-home recovery drill.

## Omdrop AirDrop

`netmojo.omdrop` v0.22.0 is pinned in `plugins.lock.json` at
`ec40cd520702d6780e4d4d9c3e2402262c0376e5`, enabled with its widget after
`omarchy.tray` in the bar's right section. Restore clones and pins it like the
other third-party plugins; `shell.json` declares its placement.

The plugin's own `omdrop setup` ran once and is idempotent: it linked the
`omdrop` command into `~/.local/bin`, installed the transient
`airdrop-receiver.service` (inactive and not enabled until `omdrop on` starts
it), set the name Apple devices will see from `~/.config/airdrop/config.toml`,
created the self-signed identity under `~/.omdrop/keys`, and linked its agent
skill as `omdrop` into `~/.agents/skills`, `~/.claude/skills`,
`~/.codex/skills`, and `~/.pi/agent/skills` (`omdrop skill remove` undoes the
links). Those paths and the receiver's runtime state stay outside Git and
outside the inventory roots, like Omastorm's caches.

The AWDL radio is the TP-Link Archer T3U (Realtek RTL8812BU, USB
`2357:012d`) on `rtw88_8822bu`, plugged into a USB 3 port — a USB 2 port
fails with protocol errors (`-71`) — and owlyd reports the card as tested.
Owly 0.5.0-1 and omdrop-owl 0.5.0-1, built from the upstream v0.5.0 release
PKGBUILDs, provide the radio backend; its hooks live in `/usr/lib/omdrop`,
and one ufw rule lets IPv6 link-local peers reach TCP 8771 on `awdl0`
(`omdrop firewall install` adds it). The adapter serves purely as the AWDL
radio; meshify's connectivity stays wired. Owly's exclusive mode parks the
card on a single channel, and its default order (44, 149, 6) collides with
Aviato's 5 GHz, which lives on channel 44 and kept kicking the laptop's
Wi-Fi off. `/etc/owly/radio.toml` pins `channels = [149]`, the clear
channel in meshify's scan, so the radio never touches Aviato's air.
`manage check` verifies both radio packages and the channel pin. Restore
reports missing prerequisites without changing the system radio configuration.
Receiving from an iPhone is proven end to end; sending additionally needs
the phone unlocked with its AirDrop sheet open while `omdrop send` runs.

The self-signed identity receives from anyone and sends to devices set to
Everyone. Sending to Contacts Only devices additionally needs an
Apple-issued AirDrop identity, which Omdrop does not obtain for you; keep it
in 1Password as the plugin's README describes. `./manage update` advances the
plugin lock after review; with a supported backend, `omdrop install-core`
then switches commands to the Rust implementation.

## Custom plugin log watch

`omarchy-plugin-watch.timer` scans new journal entries every two hours for
`io.github.edmundmiller.obsishell` and
`obsishell.service`. Its persistent calendar trigger catches up after resume
when meshify slept through a scheduled run.

The retired lock fork is no longer monitored. The third-party contest plugins
are not added to agent-assisted log sharing or automatic repair targeting.

The scanner advances a journal cursor without calling a model when no relevant
warning or error exists. When it finds one, a read-only Pi invocation classifies
the excerpt, writes a report under
`~/.local/state/omarchy-plugin-watch/reports/`, and sends a desktop
notification. Actionable reports offer **Ask Pi to fix**, which opens an
interactive agent in the plugin's source repository with the report attached;
the repair prompt permits local edits and commits but forbids pushes and
deployments. Journal excerpts are sent to the configured `openai-codex`
provider; temporary prompt and journal files are deleted after each run.

Inspect or run it directly with:

```bash
systemctl --user list-timers omarchy-plugin-watch.timer
systemctl --user start omarchy-plugin-watch.service
journalctl --user -u omarchy-plugin-watch.service --since today
```

## Steam game idle policy

Fullscreen Steam games inhibit the screensaver and lock because
game-controller input does not reset Hyprland's idle timer.

## STAR WARS: Galactic Racer

Launch `steam://rungameid/4078430` and choose **Play**. On first launch, let
the shaders compile. The player must accept the [license agreement](https://wearesecretmode.com/legal/star-wars-galactic-racer-terms-of-use)
before opening **Settings → Visuals**. Select **Custom** to expose individual
quality settings.

| Setting               | Meshify profile (RTX 2070 Super)                                                                     |
| --------------------- | ---------------------------------------------------------------------------------------------------- |
| Display               | 2560 × 1440 fullscreen, 60 FPS target                                                                |
| Upscaling and latency | NVIDIA DLSS Balanced, Reflex on                                                                      |
| High                  | Textures, view distance, landscape, foliage, anti-aliasing                                           |
| Medium                | Shaders, visual effects                                                                              |
| Low                   | Shadows, reflections, global illumination, post-processing                                           |
| Off                   | Motion blur, VSync, frame generation, ray reconstruction, hardware ray tracing (`bEnableHwrt=False`) |

Leave the ASUS XG32UCWMG at 3840 × 2160. With the screen awake and the game
fullscreen, `hyprctl monitors -j` showed 119.999 Hz and VRR active on DP-3.
The sleeping display reported 240 Hz. On December 12, 2026, Steam's FPS counter
showed 42–49 FPS at 4K with DLSS Performance and 57–61 FPS after relaunching
at 1440p with DLSS Balanced. These were short samples from **Arcade → Test
Flight → Landspeeder Ace** on Jakku, not full laps.

The original `Config/` and `SaveGames/` are in
`~/.local/state/galactic-racer/backups/20261212-122417/`. To undo graphics
changes, quit the game and restore only the relevant values from
`Config/Windows/GameUserSettings.ini` under that backup. The live file has the
same relative path under `~/.local/share/Steam/steamapps/compatdata/4078430/pfx/drive_c/users/steamuser/AppData/Local/StarWarsGalacticRacer/Saved/`.

Proton 10 reported a `wine64-preloader` crash after **Quit Game**. It had no
observed effect on saved settings: Steam removed the game from its running
list and the next launch retained the profile. A crash during a race is a
separate issue.

## Steam Remote Play to the Steam Deck

From the repo root run `hosts/steamdeck/manage path` during playback and
`hosts/steamdeck/manage monitor` with the ASUS awake. Start with the
[LAN runbook](../../../docs/runbooks/home-network.md) for UFW, the NUC detour
or wake failures. [SteamOS recovery](../../steamdeck/README.md) covers pairing
and the dock. Omarchy restore does not install UFW rules or write Steam files.

Under `~/.local/share/Steam/`, inspect `userdata/44476474/config/localconfig.vdf`
for account settings, `config/config.vdf` for global state and
`logs/streaming_log.txt` for the actual encoder and negotiation. Change settings
in Steam → Settings → Remote Play → Advanced Host Options.

| Host setting      | Verified state                                         | Evidence from `streaming_log.txt`                                  |
| ----------------- | ------------------------------------------------------ | ------------------------------------------------------------------ |
| Remote Play       | Enabled; Deck is a paired client                       | `EnableStreaming` in the account's `localconfig.vdf`               |
| Hardware encoding | On; NVENC active                                       | `Created encoder NVENC for codec 4`, `hardware_enabled=true`       |
| Encoder driver    | `libva-nvidia-driver` 0.0.18                           | runs with `NVD_BACKEND=direct` and `LIBVA_DRIVER_NAME=nvidia`      |
| Codec             | H.264 only                                             | the VA-API bridge exposes no HEVC or AV1 encode                    |
| Capture           | Games: Vulkan NV12; desktop: X11 with libyuv           | `Game Vulkan NV12 + NVENC H264`                                    |
| Resolution        | games keep local profiles; NVENC scales to the request | `capture size 3840x2160` → `Capture resolution set to 1920x1080`   |
| Bandwidth         | client-controlled; the host link is not the constraint | `Streaming bitrate: Automatic`, target 15,000, burst 75,000 Kbit/s |

Before the LAN fixes (December 13), Path of Exile 2 (2694490) negotiated
1080p at 59.9 FPS, Balanced, 15–19 Mbps, 60–69% link quality and 1–2 ms ping.
The Deck used VAAPI on RADV VANGOGH. The logged peer `192.168.1.222` was the
NUC, not the Deck's Wi-Fi address. Restart the stream after docking.

Recommended Deck settings (not verified applied), Steam → Settings → Remote Play →
**Advanced Client Options**:

| Deck setting          | Change to              | Why                                                                |
| --------------------- | ---------------------- | ------------------------------------------------------------------ |
| Resolution Limit      | Automatic              | follows the active display: the TV when docked, 1280x800 handheld  |
| Quality preset        | Beautiful              | raises the bitrate target above the ~15–19 Mbps that Balanced held |
| Bandwidth Limit       | 50 Mbit/s or Unlimited | both ends are wired when docked; Automatic settles lower on Wi-Fi  |
| HEVC Video, AV1 Video | Off                    | the host hardware-encodes H.264 only                               |
| Hardware Decoding     | On                     | confirmed working via VAAPI in the reference session               |
| Framerate Limit       | Automatic              | matched the TV's ~60 Hz in the reference session                   |

Set the TV output on the Deck under Settings → Display. For a 4K TV, choose
4K there and leave Resolution Limit automatic. The reference stream was 1080p.

### ASUS XG32UCWMG on DP-3

Run `hey asus` in a Meshify terminal for the active mode, Frame Rate Boost,
brightness, contrast and input. The managed mise path reserves only `hey asus`
outside the checkout; other commands still reach HEY mail. Requires `ddcutil`
and System Setup → DDC/CI enabled. No ASUS software is required.

Omarchy restore builds the Bend dispatcher and desktop tasks without Nix.
After changing the Bend sources, run `hosts/meshify/omarchy/setup-hey restore`
from the checkout. The Hyprland recovery hook uses the same desktop binary.

```bash
hey asus boost off     # Return from the 1080p/480 Hz mode to native resolution
hey asus brightness 10
hey asus contrast 80
hey asus input dp      # dp, hdmi1, hdmi2, usb-c
```

Every five seconds Hyprland checks the awake panel's resolution in memory.
At 1080p it runs `hey asus boost recover`, retrying every 30 seconds if needed.
Only the awake ASUS on DisplayPort with both the 480 Hz mode list and the
Boost flag set gets switched back. A 1080p game alone won't trigger it.
Use `hey asus boost on` to keep Boost for this session until native mode
returns. The physical button doesn't set that override.

Omit the value to read. Changing input can disconnect DDC, so use the monitor
to switch back if needed. Boost briefly blanks the panel. The CLI checks the
advertised modes against bit 8 of VCP FD before changing it, following the
[ASUS Windows library](https://github.com/ASUS-Display/asus-display-control/tree/b991646706a4c7386aa6dd5b67c115c78fc5e210/plugins/asus-display-control/server).
If they disagree, use Gaming → Frame Rate Boost on the monitor. Boost off
restores the 4K modes; DSC determines whether 240 Hz is available.

| System Setup → DSC Support | Meshify direct DP 1.4                         | Mac via CalDigit TS5                                             |
| -------------------------- | --------------------------------------------- | ---------------------------------------------------------------- |
| On (current)               | `3840x2160@240`, scale 2; measured 240.016 Hz | Previously black or corrupt; bypass dock for ASUS                |
| Off                        | Change pin to `3840x2160@120`                 | [Restored 4K60](../../../docs/runbooks/macbook-dock-displays.md) |

Change [monitors.lua](config/hypr/monitors.lua), `~/.config/hypr/monitors.lua`
and legacy `~/.config/hypr/monitors.conf` together. With DSC off, Hyprland
can silently fall back even though the sleeping display reports 240. Wake it,
check `hyprctl monitors all` for the advertised mode, then verify the active
rate. `misc.vrr = 2` means fullscreen only; fullscreen mpv verified VRR at 240.

### Local game profiles

Streaming leaves every game's local profile untouched, so desktop play keeps
the profiles documented in the sections above. Rocket League renders
3840x2160 16:9: full-frame on the TV, letterboxed only on the handheld's
16:10 panel; its 120 FPS cap leaves the GPU headroom the encode needs.
Galactic Racer streams closest to ideal handheld — a 1440p render at a 60
FPS cap needs a single downscale to the 800p panel — and its 16:9 output
suits the TV directly. Path of Exile 2 at 4K is the heaviest host load and
still hardware-encodes comfortably; the encode engine sat near 7% while the
host GPU ran at 83–84%.

### Fortnite from the Deck

Use **meshify**, the unlocked Omarchy desktop running Steam. **Wake Meshify**
starts a separate `meshify-gaming` container without Epic. On the Deck open
Library → Non-Steam → Fortnite, select **meshify** beside the play button,
then **Stream** (or **Connect** if running). Use the client settings above.

If the Deck stays on Steam's spinning tip while Meshify is locked, leave
the stream open and [unlock from your phone](#iphone-remote-unlock).
Steam switches to the running game without a second launch. Remote Play
prevents idle locking during play but cannot clear an existing lock.

If video freezes mid-session with Meshify unlocked, check Steam's
`logs/streaming_log.txt` on Meshify. A switch from `GameOverlay_MovieStream`
to `Desktop_MovieStream` followed by repeated `Received a frame with present
time of 0` can leave the Deck on a spinner even with Fortnite focused.
Try **Stop Streaming** → **Connect** first. If capture stays on the desktop,
confirm the match is over before choosing **Stop Game** → **Stream**.
Restarting Fortnite restored `Game Vulkan NV12 + NVENC H264` when rebooting
the Deck alone did not. Verify the lobby on the Deck before changing focus rules.

To install or upgrade the shortcut, exit Steam and Epic, run
`hosts/meshify/omarchy/fortnite-shortcut` from the checkout, then start Steam.
The installer keeps the original shortcut ID and refuses custom launch options.
Remove only that entry through Steam's Manage menu to undo.
Leave Steam compatibility tools off: the native Epic AppImage handles login,
updates, Proton and anti-cheat. Exit Epic before a fresh stream so Steam can
track the launcher and its children. Keep the local 4K profile unchanged.

If Fortnite disappears from Non-Steam, check that Steam is running on
Meshify before reinstalling. After a Steam crash, **Stream** starts fresh:
[fortnite-launch](fortnite-launch) stops the old Fortnite session only if its
bootstrapper is in this shortcut's Steam scope and predates the current Steam
client. This ends any match still running in that orphaned session. The
launcher waits up to 45 seconds for the old Easy Anti-Cheat process to exit
so the next launch doesn't race shutdown. **Stop Streaming** followed by
**Connect** keeps the same game running and skips cleanup.

If the Deck shows **Capture Failed** after a Steam restart, check the
[direct connection](../../../docs/runbooks/home-network.md) first. Steam can
switch to TCP 27037, which Meshify blocks. Restart Steam on Meshify after
the old listener exits and verify the Deck connects directly on TCP 27036.

The small splash on a white background can be Easy Anti-Cheat downloading
its 34 MB module. [Epic fetches it on every launch](https://dev.epicgames.com/docs/game-services/anti-cheat/using-anti-cheat).
Check `Downloaded` and `Launcher finished` in `anticheatlauncher.log` under
the [Fortnite prefix](docs/fortnite-secure-boot.md) before retrying.

For handheld aim, run `hosts/meshify/omarchy/fortnite-gyro` on Meshify
before launching Fortnite. Hold LT and rotate the Deck to adjust right-stick
aim. Gyro uses a 0.80 power curve and 8% minimum output. Both sticks use
a 5% inner deadzone and 10% anti-deadzone so small movements register
sooner. Relaunch Fortnite after updating. The installer upgrades earlier
generated layouts and refuses to replace custom edits.
To undo, select the stock gamepad template in Steam on Meshify.

The shortcut uses Proton's Xbox 360 identity for Steam's virtual pad. With
the original Steam identity, reconnecting virtual pad 1 registered two
XInput devices in Fortnite. Keep Steam Input enabled for the Deck layout.

L4/R4 mirror LB/RB (previous/next weapon in combat). L5 mirrors A (jump),
and R5 mirrors B (tap to build, hold to edit). The bumpers and triggers
still place pieces in Builder Pro. Steam only sees LT, so gyro can also
move the camera when placing stairs.

Fortnite syncs these settings through `ClientSettings.Sav`. Use the lobby
settings menu, not `GameUserSettings.ini` or Steam Input, to restore them.
Keep backups of the [prefix](docs/fortnite-secure-boot.md)'s `Saved/Cloud/`
and `Saved/Config/WindowsClient/GameUserSettings.ini` under `~/.local/state/`
outside Git. The local cloud file is a cache, not a way to override Epic.

| Menu                             | Saved settings                                                                                   |
| -------------------------------- | ------------------------------------------------------------------------------------------------ |
| Game → Combat                    | ADS: While Held. Auto Sort Consumables to Right: Off.                                            |
| Preferred Item Slots → Configure | On. 1 Shotgun, 2 Assault Rifle, 3 SMG, 4 Sniper/Bow, 5 Consumable Item.                          |
| Controller → Quick Weapon        | Custom Only, with Quick Weapon unbound so LB/RB cycle weapons.                                   |
| Controller → Sensitivity         | Use Advanced Options: On.                                                                        |
| Advanced → Look Sensitivity      | Horizontal 35%, vertical 30%. Both boosts 0%, ramp time 0.00 s, Instant Boost When Building off. |
| Advanced → Aim Down Sights       | Horizontal and vertical 8%. Both boosts 0%, ramp time 0.00 s, scoped speed 0.80×.                |
| Advanced → Sensitivity           | Look Dampening Time 0.00 s, Look Input Curve Linear.                                             |

Apply inside Preferred Item Slots and again after editing Controller. Quit
Fortnite and relaunch through Steam to check both pages after cloud sync.
To undo this profile, disable advanced options, re-enable consumable sorting
and restore Assault Rifle, Shotgun, Unassigned, Unassigned, Consumable Item.

If the whole controller stops responding, check that Steam Input is enabled
for the shortcut and Fortnite's **Ignore Gamepad Input** is off if shown.
On Meshify, run `test -r /dev/uinput && test -w /dev/uinput` as the Steam user.
[Valve](https://help.steampowered.com/en/faqs/view/0689-74B8-92AC-10F2)
requires both permissions for streamed controllers and lists no Linux rumble
support. Missing vibration alone doesn't mean input failed.

### Traffic priority and rollback

In Advanced Host Options, keep **Prioritize network traffic** and hardware
encoding on, NVFBC off. Steam stores `EnableTrafficPriority` as `"1"` under
`streaming_v2` in `localconfig.vdf`. Leave the hex `ClientConfig` alone:
it belongs to the client. The saved flag doesn't prove a QoS benefit.

Backups: the Steam baseline is under
`~/.local/state/steam-remoteplay/backups/20261213-185140/` (`config.vdf`,
the account `localconfig.vdf`, `streaming_log.txt`). The monitor config has
two baselines: `~/.local/state/hypr-monitors/backups/20261213-191100/`
holds the original files whose `@240` pin was a phantom, and
`~/.local/state/hypr-monitors/backups/20261213-192645/` holds the `@120`
files from before the DSC-on re-pin to `@240`. Each carries the pre-change
`hyprctl monitors -j` state; the later one also saved the DSC-on mode
list. One host-side setting has changed since that baseline:
`EnableTrafficPriority` was turned on at 20:27 on December 13, 2026, and the
pre-change `localconfig.vdf` is under
`~/.local/state/steam-remoteplay/backups/20261213-202253/` (captured with
Steam running; its sha256 matches the live file at capture time). To revert
just that toggle, flip it off in the settings page; restoring the file
itself needs Steam closed.

## Steam crash notifications

On December 1, 2026, crash notifications for `steamwebhelper` were muted at
the user's request. The mute command succeeded, and the persistent flag was
verified. Earlier Steam crash investigations had only offered to mute it.

The latest crash was a deliberate SIGTRAP in Steam's bundled CEF library
after a browser-frame connection retry failed with `BROWSER_FRAME_DISCONNECT`.
Steam recovered. The original disconnect cause remains unknown, and muting
notifications does not fix the crashes or disable core capture. Other programs'
crash notifications remain enabled.

Omarchy stores this mute in
`~/.local/state/omarchy/toggles/crash-ignore/steamwebhelper`. It persists across
reboots. `manifest.json` declares the empty marker under `local/state/`, so
`manage restore` recreates it on a fresh home, including with `--no-system
--no-secrets`. `manage check` reports a missing marker. No crash-watcher restart
is needed. To reapply the mute directly:

```bash
omarchy crash mute steamwebhelper on
```

List current mutes and verify this flag with:

```bash
omarchy crash mute
omarchy-toggle-enabled crash-ignore/steamwebhelper
```

Restore notifications with:

```bash
omarchy crash mute steamwebhelper off
```

This is temporary while the marker remains declared: the next `manage restore`
will mute it again. To keep notifications enabled across restores, remove the
marker entry from `manifest.json` and its source file, then run the command above.

Diagnosis, the earlier-offer investigation, and authorization are in the
[Steam crash conversation](https://ampcode.com/threads/T-01a23374-e35b-7732-93ac-1fdece3594a7).

## Syncthing

The Syncshell bar widget monitors Meshify's user-level `syncthing.service`.
Restore installs Syncthing and enables the service. Meshify trusts the NUC as
device `AUP2DGW-DVFZ5CT-D3TU2OH-SR7AO4A-WGAVWUE-Z2WWUTE-C67Z3KO-ERF4LQN`;
the NUC's NixOS configuration declares the reciprocal pairing and owns the
folders it offers to Meshify.

Meshify's device identity is generated state. Its current ID is recorded as
`meshify` in `modules/services/syncthing.nix`. If the identity is replaced,
update that ID and redeploy the NUC before accepting its folder offers again.

Verify the local half of the pairing with:

```bash
syncthing cli show system | jq -r .myID
syncthing cli config devices list
systemctl --user is-active syncthing.service
```

## Pi Roam

**Pi Roam** in the application launcher opens its local web UI in Omarchy's
Chromium app window at `http://127.0.0.1:8799/`. This is not a native Linux
Roam client. The launcher starts `pi-roam.service` and waits for HTTP before
opening the page. The service follows the graphical session. Roam listens on
loopback and Tailscale Serve forwards [private HTTPS](https://meshify.cinnamon-rooster.ts.net:8443/)
to it. This does not enable Funnel, enroll Meshify in Radius or replace `/usr/bin/pi`.
If Tailscale was unavailable at startup, restart `pi-roam.service` with
`systemctl --user restart pi-roam.service` once connected.

Roam 1.12+ loads Voice, Computer Use, Browser, Desktop Apps and Projects from `pi.json`.
Renovate updates these pins together with `config/pi/roam.json` for the Macs and NUC.
Open the private HTTPS address on a Mac or Windows PC connected to Tailscale
and choose **Install as app** there. The local URL only works on Meshify.
To start a project, press **+** next to **Projects** in the sidebar.
After a fresh restore, open **+ → Browser**
and choose **Install Chromium** if prompted. The first microphone tap asks you
to accept the voice license and download 1.1 GB of local models.

Meshify can host the session, but only connected Macs and Windows PCs
can share their desktops. Anyone with shell access to a machine in the session
can control its screen, and readers can see an open desktop. In a private session,
choose **+ → Remote desktop**. On a Mac, grant Accessibility and Screen & System
Audio Recording to the program Roam identifies under **Computer use tools**.

The official installer owns the Roam runtime and its updates. The recovery
manifest owns the port, user service, launcher script and desktop entry. On a
fresh host, inspect the installer and install the runtime before restore:

```bash
curl -fsSL https://pi.dev/roam/install.sh -o /tmp/install-pi-roam.sh
less /tmp/install-pi-roam.sh
sh /tmp/install-pi-roam.sh --yes --no-enroll
```

For a new browser profile, run this in a private terminal on Meshify:

```bash
pi-roam login --link --public-host meshify.cinnamon-rooster.ts.net:8443
```

Open the HTTPS proxy link on the remote computer or the loopback link on Meshify.
They share one owner sign-in that expires after ten minutes. Keep the links out of
chat, scripts, the desktop entry and logs. Provider sign-ins are configured in
Roam separately from the classic Pi CLI. The server's data, credentials and
sessions under `~/.local/share/pi/pis/`, and its state/cache, are private runtime
state, not snapshot inputs. Service stdout/stderr are suppressed because startup
can print an owner link. Use `pi-roam status` and
`systemctl --user status pi-roam.service` for lifecycle diagnostics.

To apply only this integration (without restoring unrelated desktop drift),
install the four declared files to their manifest targets, run
`systemctl --user daemon-reload`, then
`systemctl --user enable --now pi-roam.service`. Stop and disable that service to
roll back; keep the Pi data directories so sign-ins and sessions are not lost.

`./manage restore` installs [Tung's Orbs plugin](https://github.com/unreallucas/pi-roam-plugins/tree/main/packages/orbs)
after the service starts, unless you pass `--no-system`. To install just Orbs
with Roam 1.12 running, run `./setup-pi-roam-orbs restore` here. The script
verifies the pinned `packages/orbs` directory and registers only that folder
with the default server. `./setup-pi-roam-orbs check` checks the files and
loaded plugin without downloading anything. Move modified files aside before
restoring. If you disabled the plugin, run `pi-roam plugin on tung.orbs`.

Sign in to the Amp CLI and a Roam model provider. Choose **Change folder →
Amp Orb** for a new session. Only pushed project code follows you. The Orb
can use your Amp and GitHub accounts and incurs usage charges. Archive the
session when done. Restoring the plugin starts no Orb.

**Pi Roam Native** is a separate Effect/Rune preview, not a WebView wrapper.
It shows the actual local server inventory, refreshes it, and opens the web
workspace. Chat is not implemented natively yet. Its source and npm lockfile
live in `packages/pi-roam-native`; run `npm ci --ignore-scripts` there before
launching it. The recovery manifest owns its launcher and desktop entry. It
reads only `pi-roam list --json` and stores no owner links or credentials.

## Dictation

[Blood Hex](https://anoma.ly/hex/blood/), Anomaly's rewrite of Hex in Blood,
is the default dictation backend. It is a beta. Hold `F13` on the iKKEGOL foot
pedal or `F9` to record; release to transcribe and paste. `Super+Ctrl+X`
toggles, and Omarchy's `Right Alt` hold and `Alt+Space` toggle also use it.
Every binding runs `omarchy-dictation`, which reads the `blood-hex` default
and sends `start`, `stop` or `toggle` to Blood Hex's control socket through
`omarchy-dictation-blood-hex`.

Restore installs the pinned beta with `setup-blood-hex`: it downloads the
Linux tarball from Anomaly, checks its SHA-256, unpacks it to
`~/.local/lib/blood-hex/<version>`, and links `~/.local/bin/blood-hex`. To move
to a newer beta, copy the version and the `linux-x64-tar` digest from
`https://anoma.ly/release/hex/desktop/beta.json` into the script, then run
`./setup-blood-hex restore "$HOME"` and restart `blood-hex.service`.

Blood Hex reuses Rust Hex's Parakeet model in `~/.local/share/hex/models`
and has no model installer of its own. On a fresh host, install Rust Hex and
its model first, then restore:

```bash
curl -fsSL https://anoma.ly/hex/install-linux.sh -o /tmp/install-hex.sh
less /tmp/install-hex.sh
HEX_INSTALL_CHANNEL=stable sh /tmp/install-hex.sh
hex start
hex model install parakeet_unified_en
hex quit
systemctl --user disable --now voxtype.service
./manage restore --no-secrets
```

The first model download is about 731 MB. `blood-hex.service` sets
`BLOOD_HEX_HOME=~/.blood-hex`, the Macs' profile path; without it the beta
writes to `~/.blood-hex-dev`. Before each start the service applies
`config/blood-hex/settings.json` to that profile's `history.sqlite`, using the
same `sync-words.py --blood` activation as the Macs (see
[config/hex/README.md](../../../config/hex/README.md)). Declared keys win over
changes made in Blood Hex's settings window; restart the service after editing
the file. History and undeclared settings stay application state, not files to
snapshot into Git. To carry over Rust Hex history once, stop the service and
run `BLOOD_HEX_HOME=~/.blood-hex blood-hex --import-hex ~/.local/share/hex`.

The `F13` binding uses physical `code:191` because Meshify's XKB map calls that
key `XF86Tools`, not `F13`. Blood Hex's own global shortcuts read
`/dev/input` and stay off because the user is not in the `input` group; the
Hyprland bindings make that unnecessary. Terminal paste sends `Ctrl+Shift+V`
through `BLOOD_HEX_PASTE_SHIFT=1` in the service.

The beta's Linux build finds no Vulkan speech backend here, so Parakeet runs
on the CPU. A 6-second clip transcribes in about 1.3 seconds from a cold
start. It still draws its window and HUD with Vulkan through wgpu.

The bar shows Blood Hex as a red hexagon from the `edmundmiller.hex` widget,
which pulses with a soft red halo and a brighter pink core while it listens and dims
when the service is down. Click it
to toggle dictation; right-click opens Blood Hex settings. Blood Hex's own tray
item uses a generic microphone icon, so `shell.json` hides it.

Verify the backend after restore:

```bash
omarchy default dictation
./setup-blood-hex check "$HOME" && echo pinned
systemctl --user is-enabled blood-hex.service
systemctl --user is-active blood-hex.service
printf 'state\n' | socat - UNIX-CONNECT:$HOME/.blood-hex/ctl.sock
hyprctl configerrors
```

The backend must be `blood-hex`, the state must include `asr=ready`, and
`hex.service` must be inactive.

To roll back to Rust Hex, run `printf 'hex\n' > ~/.config/omarchy/defaults/dictation`,
then `systemctl --user disable --now blood-hex.service` and
`systemctl --user enable --now hex.service`. The units conflict, so only one
runs at a time. Make the same change in `config/omarchy/defaults/dictation`
and `manifest.json` to keep it across restores. With Rust Hex, Auto speech
inference selects the NVIDIA GPU; if BAR1 pressure on the RTX 2070 SUPER
causes trouble, use `hex settings set transcription_device cpu`.

### Encrypted personal words

Meshify receives personal vocabulary and replacements only. The manifest
installs `age` and `~/.local/bin/hex-sync-words`. `blood-hex.service` runs
the helper with `--blood` before Blood Hex starts; a failed sync does not
stop dictation. The helper reads
`hex-vocabulary-personal.age` and `hex-words-personal.age` from
`~/.config/dotfiles/hosts/shared/secrets`, using the dedicated host-local
`~/.ssh/hex_words_ed25519` identity. Keep that private key on Meshify with
mode `0600`. Never reuse the confined `blip_ed25519` key.

Enrollment requires that identity's public key in `host-keys.nix` and both
personal entries in `secrets.nix`, followed by re-encryption on an existing
recipient Mac. Keep work recipients unchanged. Recover the identity privately
or enroll a replacement after reinstalling Meshify; restore does not generate
or snapshot it.

Restart `blood-hex.service` after updating the ciphertext. Decryption stays in
memory. Vocabulary goes through Blood Hex's own `vocab import-hexwords`, and
encrypted replacements replace local rules for the same phrase while other
local rules stay. Phone updates require another encrypted export, not
automatic phone sync.

Rust Hex keeps its original path: its `ExecStartPost` runs `hex-sync-words`
without `--blood`, which merges through its authenticated loopback API.

### Pods integration

Restore installs the Omarchy `pods` package, enables `blood-hex.service` and
`podsd.service` at login, and
disables `hex.service`, `voxtype.service` and `librepods.service`. Pods' packaged setup owns
the `superwhisper.pods` widget and migration of the old AirPods daemon's state.
The widget follows the package version, not `plugins.lock.json`.

Blood Hex records from the system default input and, by default, releases the
microphone while idle and does not avoid Bluetooth microphones, which matches
what the Rust Hex drop-in below enforces. The rest of this section describes
the Rust Hex rollback.

The Hex service drop-in reapplies three preferences at startup: System default
microphone, Bluetooth-mic avoidance off, and release
the microphone while idle. Pods requests default-input status for its
`pods_input.*` source, which keeps playback on A2DP. `pipewire-alsa` bridges
Hex's ALSA capture to PipeWire. The Antlion remains available as a fallback
input. Voxtype's Antlion configuration stays unchanged for rollback, but its
package and speech model are no longer installed by restore.

Existing Hex models, history, and credentials remain application-owned. The
Pods integration is prepared configuration, not evidence of a live Pods install
or an AirPods microphone test. It preserves the verified Auto inference and
F13 setup above.

If Hex was already running when restore installed the drop-in, run
`hex restart` from the graphical session to apply it. That command refuses
while a dictation is active; finish it rather than forcing a restart.
After an authorized restore, verify from Meshify's graphical session:

```bash
systemctl --user is-active hex.service podsd.service
systemctl --user is-enabled hex.service podsd.service
systemctl --user is-active voxtype.service librepods.service
systemctl --user is-enabled voxtype.service librepods.service
hex status --json
hex settings get transcription_device
hex settings get microphone
hex settings get avoid_bluetooth_microphone
hex settings get release_microphone_while_idle
pods status
wpctl status
```

The retired services must be inactive and disabled or absent. With AirPods
connected, confirm a `pods_input.*` source is the default and playback stays
on A2DP during recording. Test F9 press/release and the toggle in a disposable
text field, then disconnect the AirPods and verify the Antlion fallback.
Do not restore the old AirPods daemon alongside Pods. Rollback requires
explicitly restoring the earlier service and plugin declarations; the old
Voxtype package, model, and live unit are not deleted by this migration.

## Amp desktop and runner

The AUR `amp-desktop-bin` package provides Amp's Linux app, including native
Omarchy theme integration. The manifest installs the package; Amp owns its
sign-in state, login autostart entry, and `amp-desktop-runner.service`.
Do not copy that generated service into this repository.

On a fresh host, open `amp-desktop`, sign in, and enable **Run threads on this
computer**, **Serve Home Folder**, and **Allow Terminal Access** in App Settings.
Enable **Open at Login** and keep **Show in Tray** on. Meshify's app-managed
runner is `meshify-amp-app`. Its service keeps running when the app window
closes and starts with the user session. It is unavailable while meshify sleeps.

Select Amp with `omarchy default agent --select amp`. The account dispatchers
prefer the self-updating `~/.amp/bin/amp` over the packaged CLI. Blank threads
open in Amp Desktop. Crash reports, prompts and Make actions run in the background
if Amp has a window on any workspace. Otherwise they open and focus the new
thread, even when Amp is running in the tray. Explicit selections
of another agent, provider or local model still use Omarchy's own launcher.
Run `python3 tests/test_meshify_amp_actions.py` after Omarchy updates to check
the installed entry points without starting a paid task.

**Super+5** opens the game workspace. Games Omarchy recognizes, including
Rocket League, Path of Exile 2 and native Steam games, open there without
switching your current workspace. The Steam client stays separate.

`config/hypr/autostart.lua` assigns Chrome to workspace 1, Amp Desktop to 2,
and the installed Discord web app to 4. Grok Bot opens on 9 (Super+9)
and Hypr Computer views on 10 (Super+0). BakkesMod's Proton windows open
silently on `special:bakkesmod`. Press Super+B to show or hide them.
These are initial placement rules, so windows can still be moved manually.

The BakkesMod watcher checks for a compatible mod release before starting the
injector in Rocket League's Proton 10 prefix. It verifies the GitHub release
digest, preserves existing cfg, shots, loadouts and extra plugins, and keeps
the previous installation beside `bakkesmod` as `backup-<version>-*`. To roll
back, exit the game and use `mv --exchange -T` on those two directories.
Check `~/.local/state/rocketleague-analysis/bakkesmod-launcher.log` for failures.
Steam handles Vulkan shader processing. Leave background processing enabled
in Steam Downloads and let any launch-time processing finish without Skip.

Amp's existing app-owned login entry starts it in the tray; the workspace rule
places its window when opened and does not add a second startup entry.

Only on Meshify, `manage restore` installs the checksum-pinned x86-64 Hypr Computer release,
registers its local MCP server with Amp, Codex, OpenCode, Pi and Antigravity,
and enables the user socket. The setup adapter checks the hostname before installing
the routing rule from `hypr-computer-agents.md` and the on-demand instructions
in `~/.agents/skills/using-hypr-computer/SKILL.md`. Restore links missing global instructions to `~/.agents/AGENTS.md`
and updates only the marked section in existing instruction files. `manage check`
detects missing guidance and registrations. Reload existing clients after restore.
`--no-system` copies the units without installing or registering
anything. To upgrade, change the release and digest in `setup-hypr-computer`
and compare the two user units with upstream. Click a view to take over and
press Escape twice to give it back.

The old standalone `meshify` runner is retired. Restore stops and disables
`amp-runner.service` if an old installation still has it. Its repository entries
were copied to the desktop runner during migration.

`amp-desktop-discover.timer` scans `~/src` every minute and registers new Git
checkouts with the app's configured runner. It searches two levels deep,
including ordinary linked worktrees, and skips hidden directories, symlinks,
`node_modules`, and incomplete repositories. It does not descend into a checkout.
It only adds missing registrations, so manual folder selections remain intact.
Deleted repository entries are not removed automatically.

The helper does nothing when the app's runner is disabled or offline. It never
starts or restarts a runner and leaves Amp's generated service unchanged.
Restore installs the helper and enables its timer. Add folders outside this
search in App Settings or register them directly:

```bash
amp runner dirs add --runner-id meshify-amp-app ~/.config/dotfiles ~/src/personal/example
```

Registrations persist across runner restarts. Serve Home Folder also allows
threads to work elsewhere under home without registering each directory, but
explicit registrations populate the repository picker. In that picker, select
a main checkout and press Tab to create a sibling worktree.

Verify the app-managed runner and the retired unit with:

```bash
systemctl --user status amp-desktop-runner.service
systemctl --user is-enabled amp-desktop-runner.service
systemctl --user list-timers amp-desktop-discover.timer
amp runner dirs list --runner-id meshify-amp-app
systemctl --user is-active amp-runner.service
systemctl --user is-enabled amp-runner.service
```

The old unit must be inactive and disabled or absent. Runner logs live under
`~/.config/amp-desktop/logs/`. Credentials, generated services, and runner
registrations are runtime state and are not snapshotted into Git.

## Amp self-hosted orbs

Keep the runner for existing host checkouts and host tools. The separate
`meshify-orbs` provider runs isolated per-thread checkouts under the dedicated
`amp-orbs` account. It does not replace the runner or prevent Meshify from
sleeping. Provisioning, limits, live verification and diagnostics are documented
in the [self-hosted orb runbook](../../../docs/runbooks/amp-self-hosted-orbs.md#meshify-awake-only-provider).
Its host-level setup is separate from this directory's user-state restore.

## Rocket League autostart

Hyprland calls `local/bin/rocket-league-autostart --auto` at login. It starts
Rocket League only from 17:00 inclusive to 22:00 exclusive in `America/Chicago`,
including daylight saving changes. This is a login-time check, not a daily
17:00 timer or a resume hook. It does not stop a game at 22:00.

Run `~/.local/bin/rocket-league-autostart` without `--auto` to launch at any
hour from an existing desktop session, including through an agent after wake.
Steam can consume the first launch URI while applying startup updates, so the
launcher retries every 15 seconds for up to 10 minutes and stops once the game runs.
After the first launch request, it stops retrying if Steam is no longer running,
so exiting Steam does not reopen it on the next attempt.
The evening window and retry behavior are covered by:

```bash
python3 tests/test_meshify_rocket_league_autostart.py
```

### Epic launcher memory containment

The managed desktop entry launches Epic in its own UWSM scope, and the hidden
autostart entry prevents login startup. When that desktop entry is declared,
`manage restore` also sets `minimizeToTray=false` in Epic's app-owned
`~/.local/share/com.epicgames.eglv2/settings/app-settings.json`. It backs up
existing settings and preserves other preferences and the file mode. It creates
the preference on a fresh home without copying account state into Git.
`manage check` reports a missing or re-enabled tray preference. Exit Epic before
restoring a changed preference so the running app cannot overwrite it.

### Private postgame reviews

`rocketleague-post-session.service` starts one private Amp Desktop review five minutes after Rocket League exits if a replay or completed Stats API match was recorded. Reopening the game resets the countdown. The review runs without changing displays or game mode.

Restore installs the watcher and enables the service. Set up Amp Desktop's runner and register `~/src/rocketleague-analysis-post-session` separately using the analysis repo's `docs/coaching/post-session-reports.md`. Keep credentials and game data outside dotfiles. After updating the watcher in the analysis repo, run its installer and sync both installed files back to this manifest's source paths.

### Gameplay memory recording

`rocket-league-memory-sample.timer` checks every 30 seconds and records a JSON
sample only when Rocket League is running. It leaves the game and all plugins
unchanged. Samples go to the user journal, under its existing retention policy,
without a separate growing log directory or external upload.

Each sample identifies the game session by boot ID, PID, and process start time.
It includes proportional and anonymous memory for the game and BakkesMod injector,
game-group memory and file cache, system available RAM and swap use, the five
largest other user processes by resident memory, and configured plugin names.
Map names come from the last 64 KiB of the game log; a sample can have no map
name if that tail contains no transition. Server addresses, player names,
authentication parameters, and raw game logs are not retained.

Inspect the last play session with:

```bash
journalctl --user -u rocket-league-memory-sample.service -o cat --since today \
  | jq -R 'fromjson? | select(.event == "rocketleague-memory")'
```

Compare anonymous memory across several matches and returns to the menu before
calling growth a leak. Injected plugins allocate inside the game process; the
injector's separate memory does not measure their allocations. This timer
records evidence automatically but does not start an Amp analysis or disable
plugins. Ask the thread to review the latest session when ready.

### Remote ready to play

Run this action on the always-on NUC, not on the sleeping Meshify runner:

```bash
mise --cd ~/.config/dotfiles run meshify:play
```

`bin/hey.d/meshify/play` uses the deployed `wake-meshify` command to send a
magic packet to Ethernet MAC `a8:5e:45:51:a2:e0` through `192.168.1.255`.
It waits up to five minutes for Meshify's graphical session and UWSM app daemon,
then starts `rocket-league-ready.service`. The service uses the explicit launch,
regardless of the evening window, and fails if no Rocket League process exists
after the launcher exits. Concurrent requests share the same systemd start job.
The launch can take up to 12 minutes while Steam updates. A launch failure or
lost response is reported without automatically repeating the launch command.

The connection uses normal OpenSSH on Meshify's Tailscale IP `100.81.11.67`,
port 2222. Tailscale SSH cannot connect the tagged NUC to a user-owned desktop;
neither machine's tags or ownership are changed. `meshify-play-ssh.service`
instead runs an unprivileged listener bound only to that Tailscale address.
It permits the dedicated NUC key only from `100.112.179.64` and forces
`meshify-play-dispatch`, which accepts exactly `check`, `start` and `standby`.
`standby` only reads the watchdog snapshot from the user runtime directory. Shell access,
password authentication, PTYs, forwarding, and user SSH startup scripts are
disabled. The NUC task bypasses its normal SSH config and 1Password agent, uses
`~/.ssh/meshify_play_ed25519`, and pins the server key through
`hosts/nuc/meshify-play-known-hosts`.

Private keys remain on their hosts. Restore can generate a missing Meshify
server key, but a regenerated key must be verified locally and re-pinned on the
NUC before it connects. Recover the NUC key privately with mode `0600`, or
generate a replacement and enroll its public key in
`config/meshify-play/authorized_keys`. Do not disable host-key verification or
fall back to a general-purpose identity. Update the listener, source-address
restriction and pin together if either machine's Tailscale address changes.

NetworkManager owns Ethernet wake configuration. The current
`Wired connection 1` profile has `802-3-ethernet.wake-on-lan=magic`. Restore that
setting with `nmcli connection modify 'Wired connection 1' 802-3-ethernet.wake-on-lan magic`,
then `nmcli device reapply enp5s0` on Meshify.
The Omarchy user-state restore does not recreate NetworkManager profiles.

Prefer suspend because it preserves the desktop session. The action does not
unlock the screen or launch on unrelated resumes. Cold-start readiness still
depends on firmware wake support, encrypted-disk unlock, and desktop login.
No passwordless boot or lock bypass is configured.

Inspect failures on Meshify with
`journalctl --user -u meshify-play-ssh.service -u rocket-league-ready.service`.
Run `python3 tests/test_meshify_play.py` for the action's wait/failure and
command-restriction regression tests.

On December 4, 2026, the NUC action launched the real game on workspace 5. A
separate round trip suspended Meshify at 08:26:00 Central, sent one NUC magic
packet at 08:26:48, resumed at 08:26:52, and confirmed the remote start at
08:26:59. The kernel's successful-suspend count increased from 0 to 1 with no
failed suspends. The game remained on workspace 5 and the screen stayed securely
locked. Live checks also accepted `check` and rejected an arbitrary command,
PTY allocation and forwarding. Cold boot was not tested.

Generate the current plugin inventory instead of copying it into documentation:

```bash
jq -r '.plugins[] | [.id, .url, .revision] | @tsv' plugins.lock.json
```

## Omamail updates and account recovery

The envelope opens standalone Omamail. `Super+Shift+E` opens the inbox and `Super+Shift+Alt+E` starts a message. Restore installs WebKitGTK and uses the pinned launcher's `install.sh` only when the app is missing. The app checks for signed updates itself; use Settings → Check for Updates to check immediately. `./manage update` advances the launcher separately.

The optional Meshify fork starts at Omamail 0.15.2 and pins NSH 0.9.0. Run
`./setup-omamail-jev key` with the Amp personal secret `TYPESAFE_API_KEY`
available to put it in the desktop keyring, then `./setup-omamail-jev install`
with Rust, Node 24+, jq, bubblewrap, libsecret and GTK/WebKitGTK development libraries.
Restart Omamail. Choose **Focused** in an individual or unified inbox for just
Action and Personal. **All** includes pending and unlabeled mail. Focused sorts
the loaded page, including offscreen rows. Use Load more to sort older mail.
Only Spam appears as a visible Jev label. Opening a mail notification switches
back to All so the reader can find the message even if Focused hid it.

Install enables `omamail-jev.timer` instead of the stock in-app updater. It
checks GitHub daily for a stable release descending from the installed commit
or changes to the local patch. It trusts upstream source and builds locally,
not from the signed stock binary. Compatible builds replace the app atomically
after checks and tests pass. Restart to pick up a new build. If a patch conflicts
or a build fails, the current app stays installed. Check `journalctl --user -u
omamail-jev.service` and run `./setup-omamail-jev update` to retry immediately.
`./setup-omamail-jev rollback` disables the timer and restores the original app.
After rollback, `update` does nothing until you run `install` again.

When inbox rows appear, the app sends up to 512 characters each of sender,
subject and snippet directly to TypeSafe. Local labels do not change provider
folders or flags. A spam score of at least 85% shows Spam. Only the decision
is cached under `$XDG_STATE_HOME/omamail/jev` (normally `~/.local/state`).
Uncached mail stays unlabeled if the keyring or service is unavailable.

`omamail-doctor` checks that Omamail's account list agrees with its system
keyring entries without printing account names or credentials. If Gmail has a
token but its account row was replaced by blank setup rows, repair the list
from keyring metadata:

```bash
omamail-doctor check
omamail-doctor repair
```

Quit and reopen standalone Omamail after a repair.

Repair preserves configured accounts, removes blank setup rows, adds missing
Gmail rows, and saves the previous account list under
`~/.local/state/omamail-recovery/`.

## 1Password shutdown crash

The autostart service drop-in sets `KillMode=mixed`. Systemd sends SIGTERM
only to the main process, allowing Electron to stop its GPU and zygote
children itself. The existing five-second timeout still bounds shutdown,
after which systemd kills remaining processes.

On December 2, 2026, 1Password 8.12.48 reproduced SIGILL on both isolated
service stops with the default `control-group` policy. Four stops with
`mixed` exited successfully without new reports. The earlier session-exit
journal recorded GPU-process launch failures followed by
`GPU process isn't usable. Goodbye.`. The crash dialog on the next launch
was reporting a previous shutdown failure. A full session-exit test remains
unverified; no logout, suspend, or shutdown was used to test the fix.

Pending reports were moved, not deleted or submitted, to a timestamped
directory under `~/.local/state/1password-crash-backup/`. They are private
diagnostic data and are not included in recovery snapshots. Graphics
settings, sandboxing, and crash reporting remain unchanged.

## 1Password prompt policy

On December 3, 2026, process ancestry traced repeating SSH requests to Blip's
background collector, through `~/bin/imsg`. Its stale `tailscale-ssh` transport
connected to an OpenSSH server and tried the global 1Password agent. Logs
recorded unauthorized SSH sessions about every 29 seconds, timed-out approval
dialogs, and temporary automated-unlock suppression after repeated denials.
`BatchMode=yes` did not prevent SSH-agent approval prompts.

The managed bridge now uses `transport=openssh` and the `blip-mac` SSH alias.
That alias uses only the existing `~/.ssh/blip_ed25519` key, with
`IdentityAgent none`, `IdentitiesOnly yes`, and `BatchMode yes`. It precedes
`Host *` because OpenSSH uses the first value for each option.
The dedicated connection has its own multiplexing socket. No shell restart
is needed because new bridge processes reread the configuration.

New OpenSSH invocations using this config skip the agent and interactive
prompts when Hyprland reports a locked screen. Background jobs without a
session signature use the sole running Hyprland instance. If detection is
inconclusive, normal approvals apply. Jobs that need 1Password must retry
after unlock. The rule cannot cancel queued prompts or control clients that
override these settings, contact the agent directly, or start after unlock.

The live key returned `pong` for `ssh blip-mac ping` and rejected
`ssh blip-mac true` with exit 64, confirming the Mac's `blip-dispatch`
restriction. It cannot run arbitrary commands, but it can use the bridge's
message tools without an interactive approval. A process running as this user
can read the local key and exercise those permitted tools. Keep its mode
`0600`; never commit or snapshot it. There is deliberately no agent fallback
if the key disappears or the server changes. Recover the key privately or
enroll a replacement with the same forced-command restrictions.

The manifest owns `.ssh/config` and `.config/blip/bridge.conf`, both installed
with mode `0600`. The recovery path permits exactly `.ssh/config` outside its
normal `.config` and `.local` roots, not other `.ssh` files. Initial bridge-shim
installation and private-key recovery remain explicit manual gates. Existing
SSH rules were preserved; make future local SSH edits in the tracked source.

The other prompt types are separate from this polling failure:

| Prompt            | Observed state and policy                                                                                                                                                                                                                                                                                                                                    |
| ----------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| App unlock        | Idle timeout was already 60 minutes. System-auth unlock was already enabled, with account-password confirmation every 30 days. These were left unchanged. An app restart still requires the account password before system-auth unlock becomes available. Recent logs showed password failures followed by a successful unlock and system-unlock enrollment. |
| Polkit            | The installed actions distinguish `unlock`, `authorizeCLI`, and `authorizeSshAgent`, all using `auth_self`. No passwordless rule, cached polkit authorization, PAM change, or fingerprint enrollment was added.                                                                                                                                              |
| SSH approval      | No explicit approval-scope override was present in settings. Keep the documented default, approval per application until 1Password locks. Do not select approval for all applications to solve background polling. The effective advanced GUI controls were not visually verified.                                                                           |
| CLI authorization | Desktop integration was enabled and one linked account was visible. `op whoami` reported not signed in. A bounded `op signin` reached an authorization prompt but it was dismissed, so successful session reuse was not proved. The nonterminal runner also logged that it could not find a top-level process and fell back to the caller process.           |
| Browser unlock    | Desktop browser integration was enabled. No browser-specific repeating authorization failure was established. Keep the extension integrated with the app rather than creating a separately locking browser session. Extension-side settings were not inspected.                                                                                              |

For interactive CLI work, run `op signin` once in the terminal that will run
the commands, then reuse that terminal for the batch, including `./manage
restore`. App-integrated authorization normally lasts ten idle minutes,
refreshes on use, has a twelve-hour maximum, and is revoked when 1Password
locks. A different terminal or a runner with no stable terminal identity may
need a new approval. Do not put `op signin` in shell startup, poll `op` to keep
it alive, export session tokens into dotfiles, or treat `--cache` as an
authorization cache.

Security-sensitive settings in `~/.config/1Password/settings/settings.json`
have authentication tags. Do not copy that file or hand-edit those values.
The manifest records a manual policy-verification gate instead. Keep lock on
computer lock enabled in the app. No lock, logout, suspend, or shutdown was
used for this investigation, and the existing `KillMode=mixed` fix was retained.

### Auto-lock on native Wayland

The December 3 follow-up separated the logged X11 error from native Wayland
idle detection. On Xwayland 24.1.15, ordinary XCB connections and `xset q`
succeeded, but an XCB `QueryExtension` reported `MIT-SCREEN-SAVER` absent.
An XScreenSaver idle query failed. This identifies an unavailable legacy
screen-saver interface, not a general display connection outage, and is
consistent with 1Password's `XcbEventError` during X-monitor startup.

1Password 8.12.48 also had a live `wayland-idle-mo` thread. Its installed
native module contains the separate `op_auto_lock::linux::wayland_idle`
implementation. Two runs of a temporary, read-only Wayland client bound
`ext_idle_notifier_v1` version 1 on Hyprland 0.57.2 and received an `idled`
event after a one-second notification timeout. Hyprland advertised protocol
version 2. This probe requested notifications only; it could not lock or
suspend the computer. Upstream added support for this idle protocol in
[1Password 8.12.34](https://releases.1password.com/linux/stable/#1password-for-linux-8.12.34).
No Wayland idle-monitor termination was recorded in the current app log.

These observations establish that native idle notifications work and that
1Password has its native monitor running. They do not prove the app's full
60-minute timeout. No display override, X-server permission change, app
restart, or extra lock watcher was justified or applied to silence the X11
error. A future end-to-end timeout test must distinguish native idle events
from the app actually locking and must allow the user to unlock afterward.

Computer locking also has a separate explicit path. The installed
`omarchy-system-lock` command requests the shell lock, then runs a bounded,
serialized `1password --lock` when 1Password is running. The packaged
Super+Ctrl+L binding and shell idle-lock service use that wrapper. Its local
runtime-directory and command prerequisites were present. This path does not
depend on XScreenSaver, but it was inspected rather than executed. Direct
`omarchy-shell lock lock` calls bypass the wrapper's explicit 1Password step.
Stay Awake was active during that inspection. For the current setting, see
[Idle display policy](#idle-display-policy).

References: [SSH approval and scope](https://www.1password.dev/ssh/agent/authorization),
[CLI session security](https://www.1password.dev/cli/app-integration-security),
and [Linux system authentication](https://support.1password.com/system-authentication-linux/).

## 1Password recovery items

Create a secure item named `meshify-omarchy` in the `Private` vault. Add these
concealed or multiline fields using the 1Password desktop application:

| Field                     | Contents                                             |
| ------------------------- | ---------------------------------------------------- |
| `hass-config`             | Entire `~/.config/omarchy/hass/config.json` file     |
| `hass-token`              | Home Assistant long-lived access token               |
| `ai-usagebar-config`      | Entire `~/.config/ai-usagebar/config.toml` file      |
| `ai-usagebar-credentials` | Entire `~/.config/ai-usagebar/credentials.json` file |

The separate `meshify-omamail` secure item contains:

| Field                         | Contents                                      |
| ----------------------------- | --------------------------------------------- |
| `omamail-accounts`            | Entire `~/.config/omamail/accounts.json` file |
| `omamail-credentials`         | Entire Gmail OAuth client configuration       |
| `omamail-gmail-refresh-token` | Gmail refresh token from the system keyring   |
| `omamail-fastmail-password`   | Fastmail app password from the system keyring |

The references are declared in `manifest.json`. Do not commit the resolved
values. Restore writes private files with mode `0600`; application-owned
Omamail files are bootstrapped only when missing, so recovery cannot overwrite
newer live settings. Keyring values are streamed to `secret-tool` on stdin and
never appear in argv or command output.

If 1Password is locked or an item is absent, restore preserves existing live
private state and reports warnings. A fresh host remains partially recovered
until the item is available. Initial 1Password login and AirPods pairing stay
human steps.

## OpenRouter grants

OpenRouter's API reports only purchased credits. Click the grant line in Agents
to check the [credits dashboard](https://openrouter.ai/settings/credits).
For one unrestricted grant on the same account, record both balances together:

```sh
openrouter-grant 15.50 20 2028-01-01 --purchased 3.25 --grant 'Example'
```

Use remaining grant dollars, original grant dollars and expiry, in that order.
Use `--observed YYYY-MM-DD` for an older reading. Never enter a redemption code.
The private snapshot at `~/.local/state/omarchy/agents/openrouter-grant.json`
also matches the Family Ops collector's `OPENROUTER_DASHBOARD_JSON` input.
The snapshot does not sync automatically. Refresh it after changing accounts.

## Fresh-host restore

1. Install the Omarchy version declared by `.omarchy.version` in
   `manifest.json`.
2. Clone this repository to `~/.config/dotfiles`.
3. Sign in to the 1Password CLI through the desktop application.
4. Run:

   ```bash
   cd ~/.config/dotfiles/hosts/meshify/omarchy
   MESHIFY_OMARCHY_ENGINE=bash ./manage restore
   ./setup-omarchy-blood
   ```

   Bash bootstraps the compiler packages. Later `manage` runs use the
   [Blood planner](blood-manage/README.md) by default and stop if it is missing.

5. Complete any reported manual recovery gates, then rerun `./manage check`.

Do not copy plugin repositories or generated binaries from a previous home.
Restore rebuilds them from the lockfile.

## Safe snapshot workflow

After intentionally changing a tracked Omarchy or Hyprland setting:

```bash
cd ~/.config/dotfiles/hosts/meshify/omarchy
./manage snapshot
./manage check

git diff -- config local manifest.json plugins.lock.json
```

Snapshot never reads declared private files. An unknown file under an inventoried
configuration root must be classified in `manifest.json` before snapshot can
continue.

## Temporary-home regression drill

This exercises file installation and exact plugin checkout without reading live
private state or changing host services:

```bash
cd ~/.config/dotfiles/hosts/meshify/omarchy
test_home=$(mktemp -d)
./manage restore --home "$test_home" --no-system --no-secrets
./manage check --home "$test_home" --no-system --no-secrets
rm -rf "$test_home"
```

The automated CLI regression suite uses isolated local plugin repositories:

```bash
cd ~/.config/dotfiles
python3 tests/test_meshify_omarchy_manage.py
```

## Live verification

```bash
cd ~/.config/dotfiles/hosts/meshify/omarchy
./manage check
systemctl --user is-active podsd.service hex.service
hyprctl configerrors
```

`manage check` is authoritative. A successful result may include informational
manual gates, but it must contain no errors. Restore warnings about unavailable
1Password fields mean existing state was preserved, not that a fresh private
state recovery was proved.
