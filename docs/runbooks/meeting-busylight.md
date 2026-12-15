# Meeting busylight (Luxafor Flag / Kuando Busylight)

`modules/desktop/apps/meeting-busylight.nix` (`modules.desktop.apps.meetingBusylight`) runs a user launchd agent that lights whichever USB busylight is plugged in while a meeting is on. The laptop moves between desks, so it drives the first light `busylight_core` finds.

- label: `org.nixos.meeting-busylight`
- script: `bin/meeting-busylight-monitor.py`, which calls `bin/busylight-status.py`
- logs: `/tmp/meeting-busylight.log`, `/tmp/meeting-busylight.err`

## Detection

A meeting is any physical microphone or any camera in use by any app. The monitor polls CoreAudio (`kAudioDevicePropertyDeviceIsRunningSomewhere`, skipping virtual and aggregate inputs) and CoreMediaIO every 2 seconds through `ctypes`. It needs no camera or microphone permission and works for Zoom, Meet, Teams and FaceTime alike.

The signal must hold for 20 seconds before the light turns on, so short dictation does not light it, and stay off for 15 seconds before it turns off. Tune with `BUSYLIGHT_MEETING_START_AFTER` and `BUSYLIGHT_MEETING_END_AFTER`.

LookAway's debug log was the previous signal. In LookAway 2.5.2 it logged `Meeting detected on` when Photo Booth opened the camera, but never logged the end after the camera was released, so the light stayed on.

## Post-meeting state

`meetingEndStatus` sets `BUSYLIGHT_MEETING_END_STATUS`. The default is `available` (green between meetings); seqeratop sets `offline`, so its light is lit only during meetings.

| Device                            | Behavior                                               |
| --------------------------------- | ------------------------------------------------------ |
| Luxafor Flag                      | Holds its color after a one-shot command.              |
| Busylight Omega / Kuando / Plenom | Turns off shortly after the controlling process exits. |

`busylight-status.py` therefore keeps a process alive refreshing every non-`offline` status. Don't leave a manual `busylight-status.py` running while testing; it holds the device exclusively and the agent reports `No busylight devices found!`.

## Python pin

The module uses Python 3.13: Nix's Python 3.14 aborts on `import ctypes` (libffi trampoline assertion) on macOS 27, and both the monitor and `busylight_core` (through pyserial) import it.

## Useful commands

```sh
launchctl print gui/$(id -u)/org.nixos.meeting-busylight
tail -f /tmp/meeting-busylight.log
```

Test end to end: open Photo Booth, wait about 20 seconds for the light, quit it, and the light goes off about 15 seconds later.

## References

- Busylight source: <https://github.com/JnyJny/busylight>
