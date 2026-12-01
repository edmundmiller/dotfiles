---
purpose: Diagnose Dell WD19TB dock dropouts and update its firmware from macOS.
applies_to: Seqeratop (M3 Pro MacBook Pro) on the Dell WD19TB with the Gigabyte M32U.
entrypoint: Read pmset and powerd logs, then run Homebrew fwupdtool with sudo.
verification: sudo fwupdtool get-devices shows every component on the LVFS version.
update_when: The dock, its firmware, fwupd's macOS support, the Mac port it uses, or the cause changes.
---

# Dell WD19TB dock: dropouts and firmware from macOS

Dell ships WD19TB firmware updates only as a Windows tool. fwupd, the Linux
firmware updater, also runs on macOS through Homebrew and can update every dock
component except the Thunderbolt controller. Dell does not support this path.

## Symptom and diagnosis (2026-12-01)

The Mac slept whenever the lid was closed, and seemed to turn off when the
M32U's KVM was flipped. The logs showed the dock dropping power and the
external display together for about four seconds, so the Mac saw neither a
display nor AC power while closed:

```sh
# Sleep, wake, and power-source changes with their causes.
pmset -g log | rg 'Clamshell Sleep|Using BATT|chimeOnAttach'
# Lid and display events, and powerd's closed-lid decision.
/usr/bin/log show --last 30m --style compact \
  --predicate 'process == "powerd" AND eventMessage CONTAINS[c] "clamshell"'
/usr/bin/log show --last 30m --style compact \
  --predicate 'process == "WindowServer" AND eventMessage CONTAINS[c] "display"' |
  rg -i 'added|removed'
```

Use `/usr/bin/log`; zsh's `log` builtin shadows it. Look for:

- `Entering Sleep state due to 'Clamshell Sleep'`, then a wake that reports
  `Using BATT` and a later `com.apple.chimeOnAttach` (the charger returning).
- `display 0x2 removed` at the same second as the battery switch.
- powerd's `EvaluateClamshell ... DesktopMode with AC: 0`: it saw no external
  display with AC power, which is the condition for closed-lid sleep.

Rule out the usual suspects first. Amphetamine's `Allow Closed-Display Sleep`
was already 0 (`defaults read com.if.Amphetamine`). The work-managed 15-minute
display sleep only blanks the screen. The M32U's Auto Input Switch made a sleeping
display look like the monitor turning off, so it was disabled in the monitor's menu.

## Update the firmware from macOS

1. Install fwupd and check it sees the dock. Without sudo, the `dell_dock` plugin
   fails with `USB error: Access denied (insufficient permissions)`.

   ```sh
   brew install fwupd
   sudo fwupdtool get-devices
   ```

   Expect a `WD19TB` tree with the EC, `Package level of Dell dock`, the
   RTS5413 and RTS5487 USB hubs, and the VMM5331 MST hub. The Thunderbolt NVM
   (shown in `system_profiler SPThunderboltDataType` as Firmware Version) is
   not listed: fwupd's `thunderbolt` plugin does not exist on macOS.

2. Compare with LVFS. `fwupdtool refresh` exits non-zero when the metadata is
   already current, so do not chain it with `&&`. `sudo fwupdtool get-updates`
   lists the available versions.

3. Close nothing else that matters: the monitor, keyboard, and microphone on
   the dock drop out during the update. Run:

   ```sh
   sudo fwupdtool update
   ```

   Accept each prompt. The dock stages the payloads and fwupd repeats
   `The update will continue when the device USB cable has been unplugged.`
   It then reports `Devices with the latest available firmware version`, which
   only means nothing more is queued. `get-devices` shows
   `Device is waiting for the update to be applied` until the next step.

4. Unplug only the Thunderbolt cable from the Mac. Keep the dock's power brick
   connected. Wait about 8 minutes (fwupd estimates 6 for the MST hub) and until
   the dock's lights stop blinking, then reconnect.

5. Verify with `sudo fwupdtool get-devices`. The waiting-for-update problem
   must be gone and each version must match LVFS.

## Result

| Component                      | Before      | After       |
| ------------------------------ | ----------- | ----------- |
| WD19TB EC                      | 01.01.00.03 | 01.01.00.16 |
| Package level                  | 01.00.25.01 | 01.01.03.01 |
| VMM5331 MST hub                | 05.06.03    | 05.07.08    |
| RTS5487 USB 3.1 Gen 2 hub      | 01.47       | 01.66       |
| RTS5413 USB 3.1 Gen 1 hub      | 01.21       | 01.25       |
| Thunderbolt NVM (not on macOS) | 60.60       | 60.60       |

The update stopped the power dropouts. After it, closing the lid no longer slept
the Mac or switched it to battery: powerd reported `isSleepDisabled : 16`
(closed-lid sleep blocked) and only the built-in display (`display 0x1`) left.

## Remaining cause: the Mac's front-left port (2026-12-01)

Closing the lid still left the M32U showing `Type C, no signal` with the dock's
power light on. The logs showed nothing wrong: the Mac stayed awake on AC and
macOS kept the M32U online as the main display. Pressing a key or replugging
did not bring the picture back.

Moving the dock's Thunderbolt cable from the Mac's front-left port to the
back-left port fixed it. The M32U kept its picture through repeated lid closes
at 4K 120 Hz, so lowering the refresh rate was not needed. On the back-left port
`system_profiler SPThunderboltDataType` shows the WD19TB on receptacle 1 at
40 Gb/s.

Keep the dock on the back-left port. If "no signal" on lid close returns there,
the remaining options are the Thunderbolt NVM (needs Linux fwupd on Meshify or
Dell's Windows tool), 60 Hz on the M32U, or plugging the M32U into the Mac
directly to take the dock's video path out.

Sources: Dell's [Apple host support table](https://www.dell.com/support/kbdoc/en-us/000124312)
(Windows only), the [WD19DCS admin guide](https://dl.dell.com/topicspdf/dell-wd19dcs-dock_administrator-guide_en-us.pdf)
(fwupd from LVFS on Linux), and a [MacRumors report](https://forums.macrumors.com/threads/dell-wd19-dock-with-mac.2182241/page-2)
of fwupdtool on an M1 Mac. See [macbook-dock-displays.md](macbook-dock-displays.md)
for capturing display failures with the CalDigit TS5.
