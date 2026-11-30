---
purpose: Document the Home Assistant sleep domain lifecycle and operator test paths.
applies_to: Sleep scheduling, bedtime cues, wake tracking, and Eight Sleep integration changes.
entrypoint: Start with wake_up_at.nix and the alarm-relative timing rules below.
verification: Run the sleep-domain Nix assertions and exercise the documented hidden test event.
update_when: Sleep timing, owned entities, integrations, or debug events change.
---

# Sleep Domain

Alarm-driven circadian cues, Eight Sleep scheduling, and shared Sleep Focus routines.
Manual/voice controls remain available independently of phone reporting.

Owns: `input_boolean.goodnight`, `input_boolean.edmund_awake`, `input_boolean.monica_awake`

Decision record: [`../../docs/adr/0001-alarm-driven-circadian-sleep-lifecycle.md`](../../docs/adr/0001-alarm-driven-circadian-sleep-lifecycle.md)

## Alarm-Driven Circadian Flow

The sleep lifecycle is currently driven by Edmund's next Eight Sleep smart alarm when Edmund is home. A five-minute homeostasis check runs between 8 PM and midnight, targets six 90-minute sleep cycles ending at the **start** of the smart-wake window, and applies each phase once per night.

Alarm times remain targets, not permission to shut down the shared room. Scheduled
Get Ready for Bed, Good Night and Sleep now require everyone at home to have
verified Sleep Focus readiness for two minutes, and cannot regress after Sleep.
Winding Down remains a soft cue. Deliberate manual/voice/NFC actions remain overrides.

For a 7:45 AM latest wake time with the default 30-minute smart-alarm window:

```
Winding Down  →  Get Ready for Bed  →  Good Night  →  Sleep  →  Smart Wake Window
(9:15 PM)        (9:50 PM)              (10:00 PM)    (10:15 PM) (7:15–7:45 AM)
```

Timing rules:

- **Latest Wake:** Eight Sleep alarm timestamp, or fallback latest wake time (7:45 AM weekdays / 8:00 AM weekends)
- **Ideal Wake:** Latest Wake minus 30 minutes (start of smart-alarm window)
- **Sleep:** Ideal Wake minus six 90-minute cycles (9h)
- **Good Night:** Sleep minus 15 minutes (fall-asleep buffer)
- **Get Ready for Bed:** Good Night minus 10 minutes (prep buffer)
- **Winding Down:** Sleep minus 60 minutes (circadian prelude)

### iPhone bedtime Live Activity

Scheduled phases update one `edmund-bedtime` Live Activity on Edmund's iPhone:
Winding Down (0%), Get Ready for Bed (33%), Good Night (67%), and Sleep (100%).
Progress represents scheduled phases, not verified completion of personal tasks.
The static title is **Bedtime**; each update includes the phase instructions and
target times. No chronometer is set because iOS replaces the message with its
timer. Updates replace the previous banners and arrive silently on phase changes,
not on every scheduler tick. The activity is cleared at midnight, when the
scheduling window closes. Manual/voice scripts do not send these phase updates.

Requires Home Assistant Core 2026.7+, iOS 17.2+, a Companion app supporting Live
Activities, and Live Activities enabled for Home Assistant on the phone. The phone
must reach HA for the token handshake. See the
[Companion documentation](https://companion.home-assistant.io/docs/notifications/live-activities/).

### Monica's NFC routine tracking

The mirror tag records the start of Monica's whole bedtime routine, including
face care and brushing teeth. The first nightstand scan records her arrival in
bed and stops the shared countdown without changing lights. A second nightstand
scan, at least ten seconds later, runs the existing Good Night script, including
its light, TV, desk, and blind actions. Further scans repeat Good Night without
overwriting the recorded duration.

`sensor.monica_bedtime_routine_duration` holds the last completed duration in
minutes, with `started_at` and `completed_at` attributes. HA recorder history
stores each completion, including consecutive nights with the same duration.
Its `nightly_records` attribute also keeps a rolling 365-day archive, independent
of recorder's normal 10-day History view. Each entry has `start` and `end` Unix
timestamps at one-second precision; `(end - start) / 60` gives elapsed minutes.
Compact entries keep a full year below recorder's 16 KiB attribute limit.
The archive restores across HA restarts and is included in existing HA backups.
Each completed routine drops entries older than 365 days and replaces any entry
with the same end timestamp. Expiry happens on the next completion, not during
periods without scans. Entries begin accumulating with this configuration; it
does not recover previously purged history or change other entities' retention.
This measures the whole mirror-to-bed interval, not each individual activity.

Scans are accepted from 8 PM to 4 AM while Good Morning is not running. The two
timestamp helpers restore across HA restarts. Each night ends at 4 AM, so midnight
does not reset the routine and a missed scan cannot carry into the next night.
Repeated mirror scans cannot restart timing. Without a mirror scan that night,
the first nightstand scan still records in-bed arrival but adds no duration.

The mirror also starts the existing 12-minute reminder and runs Get Ready for
Bed only if bedtime mode is off. Timing still starts if scheduled prep already
ran, without reapplying its lights. The stopwatch continues beyond 12 minutes
until the first nightstand scan. Scheduled sleep phases remain independent.

`../../_tests/test_monica_routine.py` runs the NFC events, helpers, timer, and
duration sensor in isolated Home Assistant, without physical integrations.
It covers midnight, duplicate taps, missed scans, restarts, reminder expiry,
and the yearly archive's inclusive 365-day cutoff.
Export the relevant config and run with a Python environment containing HA:

```sh
nix-instantiate --eval --strict --json --expr '
  let c = (import ./modules/services/hass/_domains/sleep/default.nix {
    lib.mkAfter = x: x;
    pkgs.systemd = "/unused";
  }).services.home-assistant.config;
  in {
    inherit (c) input_text input_boolean timer;
    template = builtins.filter (t: t ? sensor) c.template;
    automation = builtins.filter (a: builtins.elem a.id [
      "monica_mirror_nfc_get_ready_for_bed" "monica_nightstand_nfc_goodnight"
    ]) c.automation;
  }
' > /tmp/monica-routine.json
python modules/services/hass/_tests/test_monica_routine.py /tmp/monica-routine.json -v
```

### Mirror NFC countdown

Both phones receive a separate `mirror-bedtime` Live Activity with the same
absolute deadline. The chronometer ticks on-device without per-second pushes.
These are Companion Live Activities, not Apple Clock timers. At expiry, both
activities are dismissed and both phones receive "Time to brush teeth."
Cancelling the HA timer dismisses the countdowns without the reminder.

The BUSY Bar shows the same deadline in `home_assistant_mirror_bedtime` at
priority 50, with a lifetime bounded by the remaining timer duration. Scheduled
bedtime drawing yields while this timer is active and resumes when it ends.
The timer restores across HA restarts; startup resends its original deadline,
or clears stale displays if it has ended. HA does not emit `timer.finished`
for timers that expire while HA is stopped, so those do not send a reminder.

### BUSY Bar bedtime progress

During the final 30 minutes before Good Night, Home Assistant draws a countdown and five six-minute checkpoints inside a framed track on the BUSY Bar through the LAN Canvas API. Completed checkpoints are cyan, the current checkpoint is amber, and upcoming checkpoints are dim gray. The drawing uses the namespaced application `home_assistant_bedtime`, priority 50, and 75-second element timeouts. BUSY/custom firmware activity at priority 90 takes precedence. The automation never calls the Matter `light.busy_bar` entity.

The automation redraws every minute from 8 PM through midnight and whenever its alarm, presence, or sleep-state inputs change. Outside the active window it deletes only the `home_assistant_bedtime` application, restoring the prior display.

For deterministic testing, fire `busy_bar_bedtime_test_tick` with ISO8601 `now` and `target` values. The event bypasses only the presence guard; the active-window and sleep-state guards still apply.

```yaml
event_type: busy_bar_bedtime_test_tick
event_data:
  now: "2026-08-02T22:45:00-05:00"
  target: "2026-08-02T23:00:00-05:00"
```

### Hidden debug tick

For deterministic testing without changing the NUC system clock, the homeostasis automation also listens for the hidden event `sleep_homeostasis_test_tick`. Fire it with an ISO8601 `now` value to exercise the same phase logic outside the real 5-minute time-pattern tick:

```yaml
event_type: sleep_homeostasis_test_tick
event_data:
  now: "2026-05-27T21:15:00-05:00"
```

The test tick still requires Edmund to be home, but bypasses the normal 8 PM–midnight wall-clock guard and uses `event_data.now` for all scheduler timestamp math.

### 1. Winding Down

- **Trigger:** Relative to calculated Sleep time, not fixed clock time
- **Intent:** Passive circadian cueing
- **Actions:** Soft dimming/warming only for now; no hard bedtime commitment

### 2. Get Ready for Bed

- **Trigger:** Relative to calculated Good Night time
- **Intent:** Active preparation before getting into bed
- **Actions:** House/person prep for bed

### 3. Good Night

- **Trigger:** Relative to calculated Sleep time, or manual/voice activation
- **Intent:** In-bed settling phase
- **Actions:** Bedroom-focused settling; turn off bedroom lights; leave non-bedroom state alone unless explicitly part of the scene
- **Alias note:** Historical/voice phrases such as “Ignite”, “Launch Sequence”, and the old **In Bed** path are retired; the canonical domain term is **Good Night**.

### 4. Sleep

- **Trigger:** Calculated Sleep time after the fall-asleep buffer
- **Intent:** Final asleep state
- **Actions:** Deep sleep mode — everything quiet/off as appropriate, including the dog fountain and plant light

## White noise follows bedtime playback

During `input_boolean.goodnight`, one continuous minute of playback on either
`media_player.bathroom_nightstand_2` or `media_player.window_nightstand_2` turns on
the white-noise outlet. These are the Music Assistant entities: recorded BookPlayer
AirPlay sessions report `playing` here while the native HomePod entities remain
idle/off. BookPlayer reports its content as `music`, so the rule intentionally
recognizes bedroom audio during bedtime mode rather than matching book titles.

Both speakers paused, idle, or unavailable cancels the countdown; resuming starts
a fresh minute. Chapter metadata updates do not reset it. Playback already
running when bedtime mode starts also gets a full minute. No bed-presence,
heart-rate, or `sleep_done` gate is required. Good Morning cancels the countdown
and retains its existing outlet-off action. Turning the outlet off manually does
not restart it during uninterrupted playback, but a later playback session can.
Home Assistant restart or automation reload discards an in-progress countdown.

`../../_tests/test_bedtime_audio.py` exercises the exported Nix automation in an
isolated Home Assistant runtime with no physical integrations. It asserts the
one-minute setting, then accelerates the timer to one second for cancellation,
chapter-change, either-speaker, and non-bedtime playback checks. Pass the automation
JSON as its first argument using a Python environment with Home Assistant installed.

On x86_64 Linux, `hey check modules/services/hass` runs this test and the Good
Morning tests through `ha-behavior-tests`, using the merged NUC configuration
and the pinned Home Assistant package in a Nix sandbox.

Export only this domain's automation from the repository root (no host evaluation):

```sh
nix-instantiate --eval --strict --json --expr '
  let
    config = (import ./modules/services/hass/_domains/sleep/default.nix {
      lib.mkAfter = x: x;
      pkgs.systemd = "/unused";
    }).services.home-assistant.config;
  in builtins.head (builtins.filter
    (a: a.id == "white_noise_with_bedtime_audiobook") config.automation)
' > /tmp/bedtime-audio-automation.json
python modules/services/hass/_tests/test_bedtime_audio.py /tmp/bedtime-audio-automation.json -v
```

## Wake Detection (Tracking Only)

Wake detection automations still update:

- `input_boolean.edmund_awake`
- `input_boolean.monica_awake`

These booleans combine bed presence, charging, activity, explicit phone updates,
and Monica's named Sleep Focus exit. They cannot run Good Morning. Shared routines
use separate Focus-session helpers, never these inferred awake booleans.

## Good Morning

Manual/voice `script.good_morning` applies the scene immediately, even if Edmund's
Focus report is stale `Sleep`, `unknown`, unavailable, or missing. An explicit
request takes precedence over phone telemetry. HomeKit, Assist, the dashboard,
and the voice webhook continue to use this same script.

Good Morning also runs after everyone at home explicitly leaves named Sleep Focus.
Bed-presence and other inferred wake signals cannot activate it. See the shared
Focus policy below for time windows, offline behavior and restart limits.

Until someone runs Good Morning or otherwise clears `input_boolean.goodnight`,
night mode remains active. Scheduled cleaning stays blocked, mid-morning lighting
skips its scheduled action, and climate stays in Sleep when no higher-priority
mode applies. Phoebe Cam privacy also stays off under the goodnight exception,
leaving recording available. Run Good Morning when everyone is ready to end
night mode; simply waking up no longer clears it.

Activate the script, not its internal immediate-state scene. The script waits ten
minutes before turning on the desk monitor and desk POP switches to avoid the
bright display at wake-up. Activating Good Morning again restarts the delay; a
bedtime activation cancels the pending power-on.

`../../_tests/test_good_morning.py` runs the exported sleep configuration in an
isolated HA runtime, without physical integrations. It checks manual activation
with Sleep, unknown, unavailable, Work, empty, and missing Focus reports, scene
application, DJ dispatch, delayed desk power, and the goodnight re-entry guard.
Export the domain without evaluating the NUC host:

```sh
nix-instantiate --eval --strict --json --expr '
  let lib = {
    mkAfter = x: x;
    mkIf = b: x: if b then x else {};
    optional = b: x: if b then [x] else [];
  }; in (import ./modules/services/hass/_domains/sleep/default.nix {
    inherit lib;
    config = {};
    pkgs.systemd = "/unused";
  }).services.home-assistant.config
' > /tmp/good-morning-config.json
python modules/services/hass/_tests/test_good_morning.py /tmp/good-morning-config.json -v
```

### Shared Sleep Focus policy

`focus.nix` waits for everyone at home, not the first person. It runs `script.sleep`
between 8 PM and 4 AM after named Sleep entries, or `script.good_morning` between
6 AM and noon after verified Sleep exits while Goodnight is active. Both paths
debounce for two minutes and record one attempt per night, using noon as the
night boundary. Scheduled Sleep exits on the phones count as deliberate exits.
Keep Sleep active if you intend to sleep in.

Anyone with a known away presence does not block the person at home. Nobody home,
uncertain presence, missing/unavailable Focus, or no phone report within fifteen
minutes blocks the routine. The report can be the named Focus state or a valid
Companion Last Update Trigger report. An offline phone can retain its last state,
so this bounds stale-report acceptance; it cannot prove continuous connectivity.
If partners change Focus more than fifteen minutes apart and the first phone has
not reported again, use the manual routine rather than assuming readiness.

Presence changes cancel pending actions and never start one. A refresh alone does
not initiate the shared routine. Unknown/reconnected Focus reports do not certify
a Sleep session. The per-person phase helpers start `unverified` after HA restarts;
automatic morning then waits for a newly observed Sleep entry and exit. Manual
Good Morning remains available on that first morning. A short Sleep reversal
cancels a pending routine, and non-Sleep switches after a verified exit retain
awake readiness for that night.

The isolated `test_sleep_focus.py` suite exercises these transitions, two-person
coordination, freshness, restarts, time guards, cancellation and scheduler bypass.
It observes calls to the existing scripts without loading physical integrations.

### iPhone Focus name reporting

`sensor.edmunds_iphone_focus_name` belongs to Companion's `mobile_app` integration,
not a Nix template or a custom Shortcut. iOS exposes only whether a Focus is active;
the name comes from a per-Focus Home Assistant **Report Focus name** filter.
Opening Companion refreshes sensors but cannot discover an unmapped Focus name.

On each iPhone:

1. In Home Assistant Companion settings, open Sensors → Focus name, enable the
   sensor, grant Focus permission, and configure names `Sleep` and `Work`.
2. In iOS Settings → Focus → Sleep → Focus Filters, add Home Assistant's
   **Report Focus name** filter and select `Sleep`.
3. Repeat for Work, selecting `Work`. Each other Focus needing a name needs its
   own mapping. Allow Focus-status sharing with Home Assistant.
4. When safe to exercise the existing Focus-triggered bed actions, switch Sleep
   → Work → all Focus off and inspect the HA sensor. Expect `Sleep` / `true`,
   `Work` / `true`, then empty string / `false` for state / `Is focused`.

An empty name can also mean an active but unnamed Focus; inspect `Is focused`
rather than treating an empty string as proof that all Focus modes are off.
Do not reset the HA sensor on a timer or replace its name with the generic Focus
boolean: neither establishes that Sleep ended. Phone configuration/delivery must
be verified on the phone; the server-side manual bypass does not repair it.

Upstream contracts: [Focus filter intent](https://github.com/home-assistant/iOS/blob/master/Sources/App/Settings/Focus/FocusNameFocusFilterAppIntent.swift),
[sensor state and attributes](https://github.com/home-assistant/iOS/blob/master/Sources/Shared/API/Webhook/Sensors/FocusNameSensor.swift),
and [Focus report reconciliation](https://github.com/home-assistant/iOS/blob/master/Sources/Shared/Environment/FocusReport.swift).

## Apple / 8Sleep Integration

The iPhone → 8Sleep alarm sync path is intentionally declaratively disabled in Nix. iOS Home Assistant Companion does not expose a passive `sensor.<iphone>_next_alarm` entity like Android does, and `sensor.edmunds_iphone_next_alarm` does not exist in this HA instance.

Current active integrations:

**Evening Eight Sleep alarm refresh:**

- Runs every 2 minutes from 7:30–11pm while Edmund is home
- Calls `homeassistant.update_entity` for `sensor.edmund_s_eight_sleep_side_next_alarm`
- Keeps smart-alarm edits fresh during the bedtime decision window without polling all day

**Sleep Focus off → stop 8Sleep side:**

- Edmund triggers only when `sensor.edmunds_iphone_focus_name` leaves `Sleep`;
  Monica uses `sensor.monicas_iphone_focus_name` leaving `Sleep`
- Runs from 6–9am
- Turns off the alarm switch and calls 8Sleep `side_off`
- Separate automations for Edmund and Monica

## Entity Reference

### 8Sleep

| Entity                                                 | Notes                                 |
| ------------------------------------------------------ | ------------------------------------- |
| `sensor.edmund_s_eight_sleep_side_sleep_stage`         | Service target for alarm calls        |
| `sensor.edmund_s_eight_sleep_side_next_alarm`          | Latest wake / smart-alarm window end  |
| `switch.edmund_s_eight_sleep_side_next_alarm`          | Enable or disable Edmund's next alarm |
| `switch.monica_s_eight_sleep_side_next_alarm`          | Enable or disable Monica's next alarm |
| `binary_sensor.edmund_s_eight_sleep_side_bed_presence` | Bed presence (unreliable)             |
| `binary_sensor.monica_s_eight_sleep_side_bed_presence` | Bed presence (unreliable)             |

### iPhone Sensors

| Entity                                      | Notes                                            |
| ------------------------------------------- | ------------------------------------------------ |
| `sensor.edmunds_iphone_focus_name`          | Explicitly mapped Focus name (Sleep/Work)        |
| `binary_sensor.edmunds_iphone_focus`        | Any Focus active; not used for Edmund wake logic |
| `sensor.edmunds_iphone_battery_state`       | Charging / Not Charging                          |
| `sensor.edmunds_iphone_activity`            | Stationary / Walking / Unknown                   |
| `sensor.edmunds_iphone_last_update_trigger` | Launch / Siri / Manual / Background Fetch        |

(Monica equivalents: replace `edmunds` with `monicas`)
