# LookAway Busylight / Luxafor integration

This repo supports two paths for driving the plugged-in Luxafor/Busylight from LookAway.

## Current meeting-detection path: launchd log watcher

LookAway's documented Automations only run at **break start** and **break end**. They do not currently expose a documented trigger for **meeting detected** or **meeting ended**.

For meeting detection, `modules/desktop/apps/lookaway-busylight.nix` (enabled with `modules.desktop.apps.lookawayBusylight.enable` on mactraitorpro and seqeratop) defines a user launchd agent:

- label: `org.nixos.lookaway-busylight`
- source attribute: `launchd.user.agents.lookaway-busylight`
- command: Nix Python with `busylight-for-humans`, running `bin/lookaway-busylight-monitor.py`
- stdout: `/tmp/lookaway-busylight.log`
- stderr: `/tmp/lookaway-busylight.err`

`bin/lookaway-busylight-monitor.py` tails:

```text
~/Library/Application Support/LookAway/Logs/LookAway-DebugLogs.txt
```

It watches for LookAway's meeting log transitions (substring match; LookAway 2.5 prefixes them with `Pause:`, older builds with `HE Activity:`):

- start:
  - `Request received to pause with reason: meeting`
  - `Meeting detected on `
- end:
  - `Resuming pause with reason: meeting`
  - `Meeting not detected`

The pause lines only appear while LookAway's meeting smart-pause is on (Settings → Meeting detection).

On start it launches:

```sh
busylight-status.py meeting
```

On end it terminates the meeting keep-alive process and runs the post-meeting status from `modules.desktop.apps.lookawayBusylight.meetingEndStatus` (`BUSYLIGHT_MEETING_END_STATUS`). It defaults to `available` (green between meetings); seqeratop sets `offline`, so its Luxafor Flag is lit only during meetings.

The module pins Python 3.13: Nix's Python 3.14 aborts on `import ctypes` (libffi trampoline assertion) on macOS 27, and `busylight_core` imports it through pyserial.

The actual light control lives in `bin/busylight-status.py`. It prefers the current `JnyJny/busylight` Python API (`busylight_core`), with fallbacks for the older Python API and the `busylight` CLI.

### Device behavior: Luxafor Flag vs Busylight Omega

The two tested devices have different persistence behavior:

| Device                            | Observed behavior                                                                                                           | Script behavior needed                                         |
| --------------------------------- | --------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------- |
| Luxafor Flag                      | Holds its color after a one-shot command.                                                                                   | Setting `available` once can be enough.                        |
| Busylight Omega / Kuando / Plenom | Turns itself off shortly after the controlling process exits. Upstream `busylight_core` models this as a keep-alive device. | Any lit state must keep a process alive and refresh the color. |

Because the Omega needs keep-alives, `bin/busylight-status.py` treats every non-`offline` status as a keep-alive status. This is harmless for the Luxafor Flag and required for the Omega. The monitor also defaults meeting end to `available` and keeps that `available` process running, so the Omega stays green after a meeting instead of turning off.

Operational implication: do not start a manual `busylight-status.py available` process and leave it running while testing meeting transitions; it can hold exclusive access to the USB device and make the daemon report `No busylight devices found!`. Kill stale manual processes before testing the daemon.

### Useful commands

After `hey re`, inspect the launchd job:

```sh
launchctl print gui/$(id -u)/org.nixos.lookaway-busylight
```

Tail logs:

```sh
tail -f /tmp/lookaway-busylight.log /tmp/lookaway-busylight.err
```

Manual light tests using the Nix-managed Python environment from the launchd job:

```sh
python ~/.config/dotfiles/bin/busylight-status.py available
python ~/.config/dotfiles/bin/busylight-status.py meeting
python ~/.config/dotfiles/bin/busylight-status.py offline
```

If system Python does not have the dependencies, use the exact Nix Python from the active launchd plist or run after rebuilding.

## Documented LookAway Automation path: AppleScript

LookAway's documented automation path is Settings → Automation → Add Script. These scripts run on **break starts** or **break ends**, not meeting detection.

Use this path if you want the light to change during LookAway breaks.

### Start of break: turn the light on

Add this as a **Start of break** AppleScript automation:

```applescript
do shell script "/Users/emiller/.config/dotfiles/bin/busylight-status.py meeting > /tmp/lookaway-busylight-break-start.log 2>&1 &"
```

The trailing `&` is intentional: `meeting` mode keeps running to refresh the light, so AppleScript should not wait for it.

### End of break: turn the light off

Add this as an **End of break** AppleScript automation:

```applescript
do shell script "/Users/emiller/.config/dotfiles/bin/busylight-status.py offline > /tmp/lookaway-busylight-break-end.log 2>&1"
```

### If dependencies are missing from AppleScript's PATH

AppleScript runs with a minimal environment. If `busylight-status.py` cannot import its dependencies when launched from LookAway, use the Nix Python path from the generated launchd plist instead:

```applescript
do shell script "/nix/store/...-python3-...-env/bin/python /Users/emiller/.config/dotfiles/bin/busylight-status.py meeting > /tmp/lookaway-busylight-break-start.log 2>&1 &"
```

Prefer not to commit a hard-coded `/nix/store/...` path into docs unless needed; it changes after rebuilds.

## References

- LookAway AppleScript docs: <https://lookaway.com/docs/applescript/>
- LookAway Automations docs: <https://lookaway.com/docs/automations/>
- Busylight CLI docs: <https://jnyjny.github.io/busylight/cli/>
- Busylight source: <https://github.com/JnyJny/busylight>
