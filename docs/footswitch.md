---
purpose: Program the PCsensor single foot pedal to F13 without ElfKey.
applies_to: MacTraitor-Pro, Seqeratop, and Meshify with the USB 3553:b001 FootSwitch.
entrypoint: Close ElfKey, run footswitch-f13 status, then footswitch-f13 apply.
verification: Read back the saved setting, then test physical press and release.
update_when: The pedal, HID protocol, host installation, or Hex shortcut changes.
---

# Foot pedal configuration

The pedal can store F13 itself. ElfKey does not need to run afterward, and no
keyboard-remapping daemon is needed. The setting follows the pedal between hosts.
Do not rewrite its storage on every login, rebuild, or USB connection.

## The product ID is B001, not B011

The original Mac investigation captured these `ioreg` fields:

```text
"USB Vendor Name" = "PCsensor"
"USB Product Name" = "FootSwitch"
"idVendor" = 13651
"idProduct" = 45057
```

Those decimal IDs are `3553:b001`. The same investigation's `hidutil list`
explicitly printed `0x3553 0xb001`. An assistant incorrectly converted 45057
to B011 in its summary. B011 would be decimal 45073.

Source: [original hardware investigation](https://ampcode.com/threads/T-01a2208d-2bc5-76f0-9d30-eb54369bc22b).
The helper deliberately does not accept a genuine `3553:b011`. Its protocol
has not been established by this work.

## Use

After the normal, separately authorized Mac rebuild or Meshify Omarchy restore:

```sh
footswitch-f13 status
footswitch-f13 apply
footswitch-f13 status
```

`status` queries the stored configuration without changing it. `apply` prints the
old bytes, writes F13 without modifiers in hold mode, and requires an exact
read-back match. If already configured, it skips the setting write. Only slot 2
is changed. Single PCsensor pedals use the middle slot of the three-slot layout.
Strings, macros, unfamiliar responses, multiple configuration interfaces, and
missing devices cause a refusal rather than a speculative write.

Keep the old printed bytes if you need to restore the previous setting through
another configurator. There is no automatic rollback after a failed read-back.

On either supported Nix platform, the package can also run from this checkout
without host activation:

```sh
nix run .#footswitch-f13 -- status
nix run .#footswitch-f13 -- apply
```

MacTraitor-Pro installs `pkgs.my.footswitch-f13`, including Python and HIDAPI.
Close ElfKey before opening the device. If macOS denies HID access, check the
terminal's Input Monitoring permission. The helper selects only the vendor
configuration collection, never the keyboard collection. It does not change TCC.

Meshify runs Arch/Omarchy, not NixOS. Its manifest installs `python-hidapi` and a
launcher for the same source under `~/.config/dotfiles/packages/footswitch-f13/`.
It does not require Nix. The manifest does not install system-wide udev rules.
For unprivileged access, install the narrowly matched rule once on Meshify:

```sh
sudo install -m644 ~/.config/dotfiles/packages/footswitch-f13/70-footswitch-f13.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
```

Then unplug and reconnect the pedal in an active local login session. `uaccess`
grants that session access, not every user on the machine. For NixOS consumers,
`services.udev.packages = [ pkgs.my.footswitch-f13 ];` installs the same rule.
Installing a package alone does not activate its udev rules on Arch.

## Protocol and alternatives

The implementation uses Python's `hidapi` binding. Linux uses HIDAPI's hidraw
backend; macOS uses IOKit. The B001 configuration interface uses unnumbered
eight-byte reports. HIDAPI's write buffer therefore needs a leading zero report
ID in addition to these payload bytes:

| Operation              | Eight-byte payload        |
| ---------------------- | ------------------------- |
| Read slot 2            | `01 82 08 02 00 00 00 00` |
| Set slot-2 header      | `01 81 08 02 00 00 00 00` |
| F13 hold, no modifiers | `08 01 00 68 00 00 00 00` |

USB keyboard usage `0x68` is F13. Keyboard type `0x01` holds until physical
release, unlike a typed-string macro or the single-output `0x81` type.
No firmware flash, model rewrite, whole-bank erase, or trigger-mode command is
sent. Configuration writes are followed by a read, not trusted from the write
return value alone.

Sources inspected:

- [rgerganov/footswitch at 454e00b](https://github.com/rgerganov/footswitch/tree/454e00b517cf6eaaa4dc5c6c15403732bc2365aa)
  lists B001, maps `f13` to `0x68`, and defaults a single pedal to slot 2.
  Its C tool passes eight bytes directly to `hid_write`. This helper instead
  uses the explicit zero-prefix framing found in ElfKey's B001 path and the
  descriptor-based WebHID implementation below. No upstream code is vendored.
- [ElfKey Studio at 040f1e6](https://github.com/codevilot/elfkey-web/tree/040f1e6774a89fa7ad354edece17f1c4793eb86d)
  includes a real B001 configuration-descriptor test selecting report ID 0,
  model-specific key numbering, and verified-read-back writes. Its key selector
  currently covers only F1 through F12, so it is not an F13 solution unchanged.
- [Kynde/elfctl](https://github.com/Kynde/elfctl) documents the related ElfKey
  protocol and the zero HIDAPI prefix. It targets a different C140 macropad
  and Linux hidraw, so its executable is not a drop-in Mac pedal configurator.
- [ericfitz/footswitch](https://github.com/ericfitz/footswitch) supports B001 and
  F13 on macOS, but is a full menu-bar/event-tap app under a noncommercial
  license. This setup needs neither its event interception nor its code.
- [Vendor downloads](https://elfkey.com/) provided ElfKey Linux 3.2.1 for static
  inspection of report framing, single-pedal slot 2, and keyboard output modes.
  The vendor application was extracted, not installed or executed. Vendor
  resources and application code are not included in this package.

## Verification and remaining hardware check

The CLI tests use a simulated B001 peer. They check F13 encoding, report framing,
slot preservation, idempotence, read-only status, and refusal on failed read-back.
They do not prove this physical pedal's firmware or key events.

On 2026-11-30, the unchanged helper ran on MacTraitor-Pro, arm64 macOS 27.2.1,
with Python 3.12.13 and native HIDAPI 0.15.0 in an isolated environment. ElfKey
was closed. Direct `ioreg` and `hidutil` observations confirmed `3553:b001`.
HIDAPI found exactly one supported configuration collection, usage `(1, 0)`,
on interface 1.

Separate `status`, `apply`, and fresh-process `status` commands all exited 0
and read slot 2 as `08 01 00 68 00 00 00 00`. The setting already matched F13
hold, so `apply` reported `F13 hold already configured; no setting write needed`.
This verifies real-device communication and idempotence, not a changed-setting
write or persistence across unplugging. No host activation or Hex setting change
was required. See the [Mac hardware test](https://ampcode.com/threads/T-01a22e1f-6cd9-73ae-ba42-8f8eed8987cf).

A native IOHIDManager listener then matched only the `3553:b001` keyboard
collection and filtered callbacks to keyboard usage `0x68`. Edmund physically
pressed and released the pedal; the listener recorded F13 down followed by F13
up and exited 0. It did not seize the device, generate synthetic input, or capture
unrelated keyboard text. A fresh helper `status` afterward exited 0 and still
read the same F13 hold bytes.

On 2026-12-01 the pedal was moved to Seqeratop, attached through the Gigabyte
M32U's USB hub (the monitor's KVM must select this Mac's upstream, or the pedal
does not enumerate). `nix run .#footswitch-f13 -- status` read slot 2 as
`08 01 00 05 00 00 00 00` (the letter B), so the pedal had been reprogrammed
since the MacTraitor-Pro test. `apply` wrote and read back
`08 01 00 68 00 00 00 00`. Hex did not react until a Raycast hotkey bound to F13
was removed; after that, holding the pedal dictated through Hex's
`second_dictation_hotkey`. If the pedal stops working, check for another app
claiming F13 before reprogramming it.

Still verify read-back after unplug/replug and Hex starting and stopping as
intended. Linux hardware access and the native Darwin Nix package build have
not been tested.

The checked-in `config/hex/managed-settings.json` selects `right-option` as the
primary hotkey and `f13` as the secondary hotkey. This work does not change Hex's
shortcuts. Verify that the managed F13 binding is active on the attached host.
Stored pedal configuration and physical F13 events do not by themselves prove
the pedal-to-Hex path.
