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
Get Ready for Bed and Good Night require everyone at home to have verified Sleep
Focus readiness for two minutes. Sleep also accepts two occupied bed sides.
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

### Personal reminders share one in-bed target

Change **Shared in-bed target** (`input_datetime.shared_bedtime`) in Home Assistant
under Settings → Devices & services → Helpers. The default is 22:00 every night.
Use 20:45–23:44 to fit wind-down and Sleep before midnight. When Edmund is home,
a valid Eight Sleep alarm minus 9 h 45 min takes precedence within that range.
HA retains tonight's target if the alarm disappears and freezes it at wind-down.
The BUSY Bar and automatic Sleep use the same target. Scheduled Get Ready and
Good Night wait for the corresponding reminders at home before changing scenes.
If the scheduler runs first, it checks again on the next five-minute tick.

| Default | Monica               | Edmund               |
| ------- | -------------------- | -------------------- |
| 21:15   | Silent Live Activity | Silent Live Activity |
| 21:35   | Get ready (25 min)   |                      |
| 21:50   |                      | Get ready (10 min)   |
| 22:00   | Time to get in bed   | Time to get in bed   |
| 22:15   | Silent Sleep update  | Silent Sleep update  |

The prep and in-bed pushes request time-sensitive delivery. Allow it in iOS
notification and Focus settings. The buttons deliberately run the shared Get
Ready or Good Night scripts. Ignoring a reminder never operates devices.
The clock checks every minute, at startup and on return. A phone away gets no
new cue, unknown presence gets a silent update, and a late return gets only the
current step. Each phone remembers its own last cue across restarts. Good Night,
Sleep or a personal check-in ends reminders. Midnight clears both phones.

Requires Home Assistant Core 2026.7+, iOS 17.2+, a Companion app supporting Live
Activities, and Live Activities enabled for Home Assistant on the phone. The phone
must reach HA for the token handshake. See the
[Companion documentation](https://companion.home-assistant.io/docs/notifications/live-activities/).

### Optional nightstand check-in without tapping the HA banner

On **each iPhone** open Companion once and confirm the home server works. In
Shortcuts → Automation, edit any existing automation for this tag or tap + → NFC
→ Scan. Hold the top of the phone near the nightstand tag. Name it Bedtime.
Select **Run Immediately**, turn **Notify When Run** off if shown, then Next →
New Blank Automation → Add Action → Home Assistant → **Fire event**. Select the
home server. Enter `bedtime_check_in` for Event name and the matching JSON for
Event data. Save with Done and grant any first-use permission while unlocked.

| Phone  | Event data            |
| ------ | --------------------- |
| Edmund | `{"person":"edmund"}` |
| Monica | `{"person":"monica"}` |

Use the same physical tag, without rewriting it. Wake the screen to scan. Ignore
the separate HA tag URL banner: tapping that uses the older Monica-only behavior
below. Do not send `tag_scanned` from Shortcuts. Each person's first check-in
from 20:00 until 04:00 sets `input_text.<person>_in_bed_at`. Repeat check-ins
do nothing. Monica's check-in also finishes her mirror timer and measurement.
Neither phone needs a scan for the scheduled reminders or automatic Sleep.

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
Run the suite with the merged NUC configuration on Linux:

```sh
nix build --no-link .#checks.x86_64-linux.ha-behavior-tests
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

Automatic Good Morning requires both people home, verified named Sleep Focus exits,
and fresh Walking reports from both phones. This is best-effort movement detection,
not proof of physical bed exit. See the shared policy below for reporting delays,
freshness and restart limits.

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

`focus.nix` owns automatic Sleep. It waits until 15 minutes after tonight's
in-bed target (10:15 PM by default). Early iPhone wind-down cannot end reminders.
HA checks every minute until 4 AM, even without another Focus change. A missing
or previous night's target blocks shutdown. Manual Sleep still runs immediately.

When both people are home by GPS or Wi-Fi, two minutes of continuous occupancy
on both Eight Sleep sides qualifies for Sleep without phone Focus reports. Each
side must have turned on since the most recent noon. The next minute check runs
Sleep once, subject to the same target and overnight window.

Otherwise, everyone at home must enter named Sleep Focus and settle for two
minutes. A known-away partner does not block this path. Nobody home, uncertain
presence, missing/unavailable Focus, or no valid phone report in fifteen minutes
blocks it. A named Focus report or Companion Last Update Trigger can refresh
bedtime readiness. Scheduled shared-room phases retain these Focus guards.
The Sleep scene turns off both desk switches, the fountain and plant lights.

Morning is stricter about presence: both people must be home. Each needs an
observed named Sleep entry and exit, plus a new transition to Walking while home
and Goodnight is active. Each Walking report must be less than one hour old and
arrive after that person's Focus exit or no more than two minutes before it.
The allowance accommodates iOS batching, including Monica's observed movement
report 3.372 milliseconds before Focus. Sitting down does not erase fresh movement.

There is no morning clock window or separate fifteen-minute Focus freshness cap.
Edmund accepted delayed movement reports, observed one to twelve hours after
Focus exits. Morning can therefore run after noon if night mode is still on and
both Walking reports are fresh. An expired report needs a new Walking transition.
Current Focus must be valid and not Sleep; an empty name requires `Is focused`
explicitly false. The guards must remain valid through a thirty-second settling
period and pass a final check. Both paths retain one-attempt-per-noon-night markers.
Morning assigns its marker to the night when Goodnight began, so a late report
does not consume the following night's morning.

Initial Walking snapshots, attribute-only updates and HA unknown/unavailable
recovery do not count. iOS's capitalized `Unknown` activity is a valid starting
category for a new Walking transition. Departure, invalid Focus, Sleep re-entry
and night-mode changes invalidate morning evidence. Presence changes cancel
pending actions, never initiate them. Walking reports cannot start shared Sleep.

Unknown/reconnected Focus reports do not certify a Sleep session. Phase helpers
start `unverified` and movement timestamps start empty after HA restarts, so
automatic morning needs a newly observed Sleep entry and exit. Manual/voice
Good Morning remains unrestricted, including on that first morning. Eight Sleep
heart-rate freshness, temperature mode, session completion and room occupancy
are not physical bed-exit detectors and do not gate the automatic morning path.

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
5. Enable the Activity sensor and allow Motion & Fitness access for Home
   Assistant in iOS privacy settings. Keep background sensor updates enabled.
   Walking requires carrying the phone and may report late; it is not a bed mat.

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
