# Replay DJI Mic Mini hardware

Run from the dotfiles root with Swift 6.2+, Bash, Nix, jq and tar. The first run may fetch the same fixed-hash source as `default.nix`.

```sh
d=packages/hex-remote/_tests/dji
"$d/replay"                        # compare all scenarios with reviewed .expected logs
"$d/replay" "$d/usb.scenario"      # print one trace, no comparison
```

Change the controller or copy a scenario outside the directory and edit it. Run again. A log mismatch prints a diff and exits nonzero. Check the action, its timestamp and any unexpected Hex commands before changing a baseline. A single-file run prints observations only.

Replay compiles the checkout's `HexRemote` controller, `HexState` and `MicAction` with the pinned `Shutter`, `Radio` and `RadioClicks`. The build extracts the declarations into a temporary directory, substitutes virtual sleeps and strips OSLog privacy annotations. Keep the extraction in `replay` in sync when moving those declarations. Each process has its own virtual clock, receiver, input and Hex command log. No real HID access, volume changes, Bluetooth connections, settings, sockets, speech, history, cues or keystrokes. The fake Hex returns empty history after stop. This tests decisions, not transcription, insertion, drivers or audio quality.

## Script a scenario

Start each line with absolute milliseconds in increasing order. Lines starting with `#` are comments. End with a later `check` to let pending timers run.

| Event                                        | Effect                                                                                                                                   |
| -------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| `plug`, `unplug`                             | Attach and select the USB receiver, or remove it.                                                                                        |
| `input none`, `input usb`, `input bluetooth` | Select a virtual input independently of HID.                                                                                             |
| `tx receiver`, `tx bluetooth`                | Route subsequent transmitter presses. Switching modes does not unplug the receiver.                                                      |
| `link`                                       | Emit the USB report pair 3 ms apart, or one Bluetooth sample burst.                                                                      |
| `hid 6 1 0`, `hid 6 0 0`                     | Inject decimal bytes directly at the receiver, independent of TX mode.                                                                   |
| `switch O`, `switch L`, `switch H`, `power`  | Mark physical actions. No verified HID mapping yet. Add observed `hid` lines after the marker if captured.                               |
| `spp 0100000`, `controls 85 22 …`            | One independent Bluetooth serial burst of button levels (110 ms each) or recorded control bytes. Use one line for a multi-press gesture. |
| `cancel on`, `cancel off`                    | Toggle spaced cancellation, initially off.                                                                                               |

## Evidence and limits

- `receiver.json` is the December 31, 2026 UTC MacTraitor-Pro snapshot. Run `"$d/snapshot"` on macOS to inspect the current registry, default audio input and paired DJI state without taking the device. The USB descriptor maps report 6 bits 0 and 1 to consumer usages 233 and 234. Only 233 was measured on this transmitter.
- `usb.scenario` uses the [raw link probe](https://ampcode.com/threads/T-01a2be30-f712-7707-9e56-effa8b469c96) with 3 ms inferred from event ages. The Mac's `hex-remote` Gesture logs on December 30 at 18:24:05 and 18:24:10 CST showed stops at 5142 and 3021 ms. The [prior trial](https://ampcode.com/threads/T-01a2c748-dfa2-736f-8d93-255b0ed353f1) reported cancellation at 2962 ms with spaced cancellation enabled. Inter-trial gaps, disconnects and overlapping usages are scripted.
- `receiver-switch.scenario` and `transmitter-power.scenario` preserve the Mac's USB callback times. Each recorded two link taps with 2 ms between reports. The cue comments identify prompts, not proof of a physical action. Neither window contained any other reports. The first power cue was uncertain, so the second run isolated it.
- `bluetooth-idle.scenario` and `bluetooth-link.scenario` preserve seven consecutive status reports each from MacTraitor-Pro. The idle run had 114 valid reports. The tap run had 89 with no interruptions. One idle report, one pressed and five idle reproduce its single `SPP dictate` decision. The timestamps mark connection and export, not individual packets. No voice bytes are stored.
- Direct Bluetooth uses classic SPP, not BLE. Replay wraps captured `controls` in synthetic packets with zeroed voice payloads. The `spp` and Bluetooth `link` shortcuts use the pinned upstream `Tests/RadioFixtures` samples. The corrupt example flips a button bit without updating the checksum. `SPP dictate` is a decoder result only. The desktop app accepts USB only.

## Collect new samples on a Mac

Quit Hex Remote and other receiver clients before capture. Prompts go to stderr and the Mac's built-in speakers when available. Append `--silent` for text alone. `CaptureDJI.swift usb` takes exclusive access to the consumer collection for 42 seconds. Follow its prompts, then restore the switch. The two link taps bracket the switch and power tests as positive controls. Discard a run if either tap is missing. The final unplug is a synthetic cleanup event.

```sh
swift "$d/CaptureDJI.swift" usb > .amp/in/dji-usb.scenario
"$d/replay" .amp/in/dji-usb.scenario
```

For the second sample, unplug the receiver and connect the paired transmitter in Bluetooth settings. Check that both input and output use the Mac. macOS can select the transmitter as output when it connects, and hands-free audio can stall the serial stream. The recorder waits up to 90 seconds for a connection and opens only advertised serial channel 12. It asks for a tap once data is flowing, then stops on a stall without retrying. It retains control octets, discarding audio and rebuilding packet boundaries on replay. Tap link once when prompted. Check for valid reports and one decoded action. Restore receiver mode, the original sound input and Hex Remote afterward.

```sh
swift "$d/CaptureDJI.swift" bluetooth > .amp/in/dji-bt.scenario
"$d/replay" .amp/in/dji-bt.scenario
```
