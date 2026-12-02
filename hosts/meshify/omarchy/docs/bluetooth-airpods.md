---
purpose: Recover meshify Bluetooth and connect its AirPods through BlueZ, PipeWire, and Pods.
applies_to: A stale Bluetooth widget, stuck AirPods pairing, audio routing, or switching AirPods models.
entrypoint: Verify adapter power with `omarchy bluetooth power is-on` and `bluetoothctl show`.
verification: Confirm BlueZ connection, PipeWire routing, and a connected pods status snapshot.
update_when: Omarchy Bluetooth helpers, the USB adapter, AirPods models, PipeWire, or Pods behavior changes.
---

# Bluetooth and AirPods recovery

Meshify uses a TP-Link USB Bluetooth adapter. AirPods recovery crosses four
independent layers:

1. BlueZ owns adapter power, pairing, trust, and the device connection.
2. The stock Omarchy Bluetooth panel displays BlueZ through Quickshell.
3. PipeWire owns the selected audio profile and default output.
4. `podsd.service` owns Pods' battery, controls, and high-quality microphone.

A green layer does not prove that the next layer is healthy. Check them in that
order instead of treating the Pods panel as the Bluetooth source of truth.

The Hex/Pods migration is prepared in the recovery configuration. The adapter
and pairing observations below were recorded with the previous Omapods daemon;
the new microphone and widget still need live verification on Meshify.

## Adapter power and a stale bar widget

On the tested Omarchy `4.0.0-1` installation, the bar said Bluetooth was off
after the USB adapter had been disabled, although the adapter was present,
unblocked, powered, and scanning. Use the backend as the live check:

```bash
omarchy bluetooth power is-on
a=$?; echo "power check: $a"
rfkill list bluetooth
bluetoothctl show
systemctl is-active bluetooth.service
lsusb | grep -i bluetooth
```

`omarchy bluetooth power is-on` returns zero when Omarchy sees any powered
controller. If it succeeds and `bluetoothctl show` reports `Powered: yes`,
treat an off bar icon as stale Quickshell state and reload only the shell:

```bash
omarchy restart shell
```

The recurring Quickshell warning `Failed to stop discovery ... No discovery
started` did not indicate a dead adapter on this host. Recheck `rfkill` and
`bluetoothctl show` before changing hardware or restarting BlueZ.

## Pairing mode versus a BLE advertisement

AirPods can publish their name and Apple manufacturer data over BLE while they
are not pairable as classic Bluetooth headphones. That state made the Omarchy
panel remain on **Pairing** until its 20-second pending timer expired. The
installed `omarchy-bluetooth-device` helper also tolerates failed `pair`,
`trust`, and `connect` calls, so its exit status did not expose the failure.
Inspect its installed source after an Omarchy update before relying on this
quirk:

```bash
readlink -f "$(command -v omarchy-bluetooth-device)"
```

For AirPods Pro, put both pods in the case, close it for 30 seconds, open it,
and hold the rear setup button until the light continuously flashes white. If
that fails, continue holding for about 15 seconds until the light flashes amber
and then white. For AirPods Max, hold the noise-control button for about five
seconds until the light flashes white. Keep nearby Apple devices from taking
the connection during recovery.

Confirm the classic audio advertisement before pairing:

```bash
bluetoothctl --timeout 20 scan bredr
bluetoothctl devices | grep -i airpods
bluetoothctl info <MAC>
```

A pairable record reports `Class`, `Icon: audio-headphones`, and later the
`Audio Sink` UUID. A BLE-only record may show the name, RSSI, and
`ManufacturerData` but no headphone class; pairing that record only times out.
Once the headphone record is present, bypass the panel so BlueZ prints the real
result:

```bash
bluetoothctl pair <MAC>
bluetoothctl trust <MAC>
bluetoothctl connect <MAC>
bluetoothctl info <MAC>
```

A complete result has `Paired: yes`, `Bonded: yes`, `Trusted: yes`, and
`Connected: yes`. BlueZ may rename the Pro to `Edmund’s AirPods Pro - Find My`
after service discovery; Omapods normalizes it back to `Edmund’s AirPods Pro`,
so those names are the same hardware. The known meshify devices identify as:

| Device               | Model number | Omapods model       |
| -------------------- | ------------ | ------------------- |
| Edmund's AirPods Pro | `A3063`      | AirPods Pro 3       |
| Edmund's AirPods Max | `A3184`      | AirPods Max (USB-C) |

Discover Bluetooth addresses live instead of caching them here. Never commit
the pairing keys under `~/.config/AirPodsTrayApp`; re-pairing remains the
recovery boundary.

## Audio and Pods after pairing or switching models

Pairing does not prove the output is selected. Select the AirPods in the stock
Audio panel and verify both input and output with:

```bash
wpctl status
```

Keep playback on an A2DP profile, such as the previously tested
`a2dp-sink-sbc_xq`. Pods publishes a separate `pods_input.*` PipeWire source
and requests default-input status when it appears. Hex follows System default
and disables its Bluetooth-microphone avoidance so it does not move that
stream to the Antlion. `pipewire-alsa` provides Hex's ALSA compatibility.
Do not select the ordinary BlueZ HFP/HSP microphone; it still sacrifices
playback quality. Verify the source and A2DP profile during actual recording.

When switching between the Pro and Max, BlueZ and PipeWire can be connected
while a control daemon has stale state. Inspect Pods before considering a
targeted restart:

```bash
pods status
systemctl --user is-active podsd.service
journalctl --user -u podsd.service -n 30
```

If needed, restart only `podsd.service`, not BlueZ. Do not re-enable
`librepods.service` alongside it. Pods' packaged user setup migrates the old
daemon's state and widget; pairing keys and settings stay out of Git.

Auto-reconnect when a bud is inserted, and case battery while disconnected,
require BlueZ's `Experimental = true` under `[General]` in
`/etc/bluetooth/main.conf` and an adapter with advertisement monitoring.
Inspect the existing setting before requesting a privileged change or Bluetooth
restart. Pods must have seen the AirPods connected once. This repository does
not yet manage that system-level setting for Meshify.
