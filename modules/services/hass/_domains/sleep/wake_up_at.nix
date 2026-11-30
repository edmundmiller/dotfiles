# Alarm-relative wake/sleep scheduler for the sleep domain.
#
# Calculates bedtime phases from Edmund's Eight Sleep smart alarm when Edmund is home.
# Imported by ./default.nix so the main sleep domain file can keep scenes/scripts
# separate from the schedule/homeostasis logic.
{ lib, ... }:
let
  inherit (import ../../_lib.nix) ensureEnabled notificationPalette;

  edmund = {
    # Eight Sleep next alarm timestamp. iOS Home Assistant Companion does not
    # expose a passive next-alarm sensor, so use the existing Eight Sleep alarm as
    # tonight's schedule source: latest wake time -> ideal smart-window wake
    # target -> sleep target -> bedtime phases.
    nextAlarm = "sensor.edmund_s_eight_sleep_side_next_alarm";

    # Person presence entity; the homeostasis automation only runs when Edmund
    # is home so travel/away alarms do not drive apartment lighting.
    presence = "person.edmund_miller";

    # Edmund's phone notification service. Monica is intentionally future-only
    # until the fallback alarm/presence path is added.
    notify = "notify.mobile_app_edmunds_iphone";
  };

  busyBarBaseUrl = "http://192.168.1.207";
  busyBarApplicationName = "home_assistant_bedtime";
  busyBarMirrorApplicationName = "home_assistant_mirror_bedtime";
  # Alarm timing must not shut down the shared room before everyone is ready.
  # Manual/NFC scripts remain deliberate overrides; winding-down stays a cue.
  sharedSleepConditions = [
    {
      condition = "state";
      entity_id = "binary_sensor.sleep_focus_everyone_asleep";
      state = "on";
      "for".minutes = 2;
    }
    {
      condition = "state";
      entity_id = "input_boolean.sleep_done";
      state = "off";
    }
    {
      # An alarm edit can reset the schedule's phase flags. It must not undo
      # the once-per-night shared Focus shutdown that already completed.
      condition = "template";
      value_template = ''
        {% set start = today_at('12:00') %}
        {% set night = (start - timedelta(days=1) if now() < start else start).date().isoformat() %}
        {{ states('input_text.sleep_focus_last_sleep') != night }}
      '';
    }
  ];
  busyBarEveningTickTriggers =
    map
      (hours: {
        platform = "time_pattern";
        inherit hours;
        minutes = "/1";
        id = "tick";
      })
      [
        "20"
        "21"
        "22"
        "23"
      ];
in
{
  services.home-assistant.config.rest_command = {
    busy_bar_bedtime_draw = {
      url = "${busyBarBaseUrl}/api/display/draw";
      method = "post";
      content_type = "application/json";
      timeout = 3;
      payload = ''
        {
          "application_name": "${busyBarApplicationName}",
          "priority": 50,
          "elements": [
            {
              "id": "countdown",
              "type": "countdown",
              "timestamp": "{{ target_ts | int }}",
              "direction": "time_left",
              "show_hours": "when_non_zero",
              "x": 36,
              "y": 0,
              "align": "top_mid",
              "color": "#FFFFFFFF",
              "timeout": 75
            },
            {
              "id": "checkpoint_track",
              "type": "rectangle",
              "x": 1,
              "y": 10,
              "width": 70,
              "height": 6,
              "fill": "solid",
              "fill_colors": ["#000000FF"],
              "border_width": 1,
              "border_color": "#404040FF",
              "timeout": 75
            },
            {
              "id": "checkpoint_1",
              "type": "rectangle",
              "x": 2,
              "y": 11,
              "width": 12,
              "height": 4,
              "fill": "solid",
              "fill_colors": ["{{ '#00D4FFFF' if filled_count | int >= 1 else '#FFB000FF' if filled_count | int + 1 == 1 else '#202020FF' }}"],
              "border_width": 0,
              "timeout": 75
            },
            {
              "id": "checkpoint_2",
              "type": "rectangle",
              "x": 16,
              "y": 11,
              "width": 12,
              "height": 4,
              "fill": "solid",
              "fill_colors": ["{{ '#00D4FFFF' if filled_count | int >= 2 else '#FFB000FF' if filled_count | int + 1 == 2 else '#202020FF' }}"],
              "border_width": 0,
              "timeout": 75
            },
            {
              "id": "checkpoint_3",
              "type": "rectangle",
              "x": 30,
              "y": 11,
              "width": 12,
              "height": 4,
              "fill": "solid",
              "fill_colors": ["{{ '#00D4FFFF' if filled_count | int >= 3 else '#FFB000FF' if filled_count | int + 1 == 3 else '#202020FF' }}"],
              "border_width": 0,
              "timeout": 75
            },
            {
              "id": "checkpoint_4",
              "type": "rectangle",
              "x": 44,
              "y": 11,
              "width": 12,
              "height": 4,
              "fill": "solid",
              "fill_colors": ["{{ '#00D4FFFF' if filled_count | int >= 4 else '#FFB000FF' if filled_count | int + 1 == 4 else '#202020FF' }}"],
              "border_width": 0,
              "timeout": 75
            },
            {
              "id": "checkpoint_5",
              "type": "rectangle",
              "x": 58,
              "y": 11,
              "width": 12,
              "height": 4,
              "fill": "solid",
              "fill_colors": ["{{ '#00D4FFFF' if filled_count | int >= 5 else '#FFB000FF' if filled_count | int + 1 == 5 else '#202020FF' }}"],
              "border_width": 0,
              "timeout": 75
            }
          ]
        }
      '';
    };

    busy_bar_bedtime_clear = {
      url = "${busyBarBaseUrl}/api/display/draw?application_name=${busyBarApplicationName}";
      method = "delete";
      timeout = 3;
    };

    busy_bar_mirror_bedtime_draw = {
      url = "${busyBarBaseUrl}/api/display/draw";
      method = "post";
      content_type = "application/json";
      timeout = 3;
      payload = ''
        {
          "application_name": "${busyBarMirrorApplicationName}",
          "priority": 50,
          "elements": [
            {
              "id": "countdown",
              "type": "countdown",
              "timestamp": "{{ target_ts | int }}",
              "direction": "time_left",
              "show_hours": "when_non_zero",
              "x": 36,
              "y": 3,
              "align": "top_mid",
              "color": "#FFFFFFFF",
              "timeout": {{ remaining_seconds | int }}
            }
          ]
        }
      '';
    };

    busy_bar_mirror_bedtime_clear = {
      url = "${busyBarBaseUrl}/api/display/draw?application_name=${busyBarMirrorApplicationName}";
      method = "delete";
      timeout = 3;
    };
  };

  services.home-assistant.config.automation = lib.mkAfter (ensureEnabled [

    # Keep the Eight Sleep alarm fresh only during the evening decision window.
    # The integration can lag after changing the smart alarm in the app; forcing
    # an entity update every couple of minutes here keeps the scheduler aligned
    # without polling the cloud all day.
    {
      alias = "Refresh Eight Sleep Wake Schedule";
      id = "refresh_eight_sleep_wake_schedule";
      description = "Refresh Eight Sleep alarm during the bedtime planning window";
      mode = "single";
      trigger = {
        platform = "time_pattern";
        minutes = "/2";
      };
      condition = [
        {
          condition = "time";
          after = "19:30:00";
          before = "23:00:00";
        }
        {
          condition = "state";
          entity_id = edmund.presence;
          state = "home";
        }
      ];
      action = [
        {
          action = "homeassistant.update_entity";
          target.entity_id = edmund.nextAlarm;
        }
      ];
    }

    # Alarm-relative sleep lifecycle. Checks every 5 minutes 8 PM–midnight.
    # Hidden debug hook: fire event `sleep_homeostasis_test_tick` with `{ now: ISO8601 }`
    # to exercise the phase logic without changing the system clock.
    {
      alias = "Circadian Sleep Homeostasis";
      id = "circadian_sleep_homeostasis";
      description = "Alarm-driven Winding Down → Get Ready for Bed → Good Night → Sleep lifecycle";
      mode = "single";
      trigger = [
        {
          platform = "time_pattern";
          minutes = "/5";
          id = "schedule_tick";
        }
        {
          platform = "event";
          event_type = "sleep_homeostasis_test_tick";
          id = "test_tick";
        }
      ];
      condition = [
        {
          condition = "state";
          entity_id = edmund.presence;
          state = "home";
        }
        {
          condition = "or";
          conditions = [
            {
              condition = "trigger";
              id = "test_tick";
            }
            {
              condition = "time";
              after = "20:00:00";
              before = "00:00:00";
            }
          ];
        }
      ];
      variables = {
        raw_alarm = "{{ states('${edmund.nextAlarm}') }}";
        # Default latest wake time if Eight Sleep has no readable next alarm:
        # 7:45 AM for Monday-Friday wake days, 8:00 AM for Saturday/Sunday wake
        # days. The ideal wake target is 30 minutes earlier, at the start of the
        # Eight Sleep smart-alarm window.
        #
        # HA renders automation variables independently, so derived timestamps
        # intentionally duplicate the wake-time expression instead of referring
        # to sibling variables such as `default_alarm_ts` or `alarm_ts`.
        alarm_ts = ''
          {%- set raw_alarm = states('${edmund.nextAlarm}') -%}
          {%- set test_now = trigger.event.data.now if trigger.id == 'test_tick' and trigger.event.data.now is defined else none -%}
          {%- set base_now = as_datetime(test_now) if test_now else now() -%}
          {%- set wake = base_now + timedelta(days=1) -%}
          {%- set weekend = wake.isoweekday() in [6, 7] -%}
          {%- set fallback = as_timestamp(wake.replace(hour=(8 if weekend else 7), minute=(0 if weekend else 45), second=0, microsecond=0)) -%}
          {%- if raw_alarm not in ['unknown', 'unavailable', 'none', ""] -%}
            {{ as_timestamp(raw_alarm, fallback) }}
          {%- else -%}
            {{ fallback }}
          {%- endif -%}
        '';
        schedule_key = ''
          {%- set raw_alarm = states('${edmund.nextAlarm}') -%}
          {%- set test_now = trigger.event.data.now if trigger.id == 'test_tick' and trigger.event.data.now is defined else none -%}
          {%- set base_now = as_datetime(test_now) if test_now else now() -%}
          {%- set wake = base_now + timedelta(days=1) -%}
          {%- set weekend = wake.isoweekday() in [6, 7] -%}
          {%- set fallback = as_timestamp(wake.replace(hour=(8 if weekend else 7), minute=(0 if weekend else 45), second=0, microsecond=0)) -%}
          {%- if raw_alarm not in ['unknown', 'unavailable', 'none', ""] -%}
            {{ raw_alarm }}
          {%- else -%}
            default:{{ fallback | timestamp_custom('%Y-%m-%dT%H:%M:%S%z', true) }}
          {%- endif -%}
        '';
        now_ts = ''
          {%- set test_now = trigger.event.data.now if trigger.id == 'test_tick' and trigger.event.data.now is defined else none -%}
          {%- set base_now = as_datetime(test_now) if test_now else now() -%}
          {{ as_timestamp(base_now) }}
        '';
        ideal_wake_ts = ''
          {%- set raw_alarm = states('${edmund.nextAlarm}') -%}
          {%- set test_now = trigger.event.data.now if trigger.id == 'test_tick' and trigger.event.data.now is defined else none -%}
          {%- set base_now = as_datetime(test_now) if test_now else now() -%}
          {%- set wake = base_now + timedelta(days=1) -%}
          {%- set weekend = wake.isoweekday() in [6, 7] -%}
          {%- set fallback = as_timestamp(wake.replace(hour=(8 if weekend else 7), minute=(0 if weekend else 45), second=0, microsecond=0)) -%}
          {%- set latest_wake = as_timestamp(raw_alarm, fallback) if raw_alarm not in ['unknown', 'unavailable', 'none', ""] else fallback -%}
          {{ latest_wake - 30 * 60 }}
        '';
        sleep_ts = ''
          {%- set raw_alarm = states('${edmund.nextAlarm}') -%}
          {%- set test_now = trigger.event.data.now if trigger.id == 'test_tick' and trigger.event.data.now is defined else none -%}
          {%- set base_now = as_datetime(test_now) if test_now else now() -%}
          {%- set wake = base_now + timedelta(days=1) -%}
          {%- set weekend = wake.isoweekday() in [6, 7] -%}
          {%- set fallback = as_timestamp(wake.replace(hour=(8 if weekend else 7), minute=(0 if weekend else 45), second=0, microsecond=0)) -%}
          {%- set latest_wake = as_timestamp(raw_alarm, fallback) if raw_alarm not in ['unknown', 'unavailable', 'none', ""] else fallback -%}
          {%- set ideal_wake = latest_wake - 30 * 60 -%}
          {{ ideal_wake - 6 * 90 * 60 }}
        '';
        winding_down_ts = ''
          {%- set raw_alarm = states('${edmund.nextAlarm}') -%}
          {%- set test_now = trigger.event.data.now if trigger.id == 'test_tick' and trigger.event.data.now is defined else none -%}
          {%- set base_now = as_datetime(test_now) if test_now else now() -%}
          {%- set wake = base_now + timedelta(days=1) -%}
          {%- set weekend = wake.isoweekday() in [6, 7] -%}
          {%- set fallback = as_timestamp(wake.replace(hour=(8 if weekend else 7), minute=(0 if weekend else 45), second=0, microsecond=0)) -%}
          {%- set latest_wake = as_timestamp(raw_alarm, fallback) if raw_alarm not in ['unknown', 'unavailable', 'none', ""] else fallback -%}
          {%- set ideal_wake = latest_wake - 30 * 60 -%}
          {{ ideal_wake - 6 * 90 * 60 - 60 * 60 }}
        '';
        goodnight_ts = ''
          {%- set raw_alarm = states('${edmund.nextAlarm}') -%}
          {%- set test_now = trigger.event.data.now if trigger.id == 'test_tick' and trigger.event.data.now is defined else none -%}
          {%- set base_now = as_datetime(test_now) if test_now else now() -%}
          {%- set wake = base_now + timedelta(days=1) -%}
          {%- set weekend = wake.isoweekday() in [6, 7] -%}
          {%- set fallback = as_timestamp(wake.replace(hour=(8 if weekend else 7), minute=(0 if weekend else 45), second=0, microsecond=0)) -%}
          {%- set latest_wake = as_timestamp(raw_alarm, fallback) if raw_alarm not in ['unknown', 'unavailable', 'none', ""] else fallback -%}
          {%- set ideal_wake = latest_wake - 30 * 60 -%}
          {{ ideal_wake - 6 * 90 * 60 - 15 * 60 }}
        '';
        get_ready_ts = ''
          {%- set raw_alarm = states('${edmund.nextAlarm}') -%}
          {%- set test_now = trigger.event.data.now if trigger.id == 'test_tick' and trigger.event.data.now is defined else none -%}
          {%- set base_now = as_datetime(test_now) if test_now else now() -%}
          {%- set wake = base_now + timedelta(days=1) -%}
          {%- set weekend = wake.isoweekday() in [6, 7] -%}
          {%- set fallback = as_timestamp(wake.replace(hour=(8 if weekend else 7), minute=(0 if weekend else 45), second=0, microsecond=0)) -%}
          {%- set latest_wake = as_timestamp(raw_alarm, fallback) if raw_alarm not in ['unknown', 'unavailable', 'none', ""] else fallback -%}
          {%- set ideal_wake = latest_wake - 30 * 60 -%}
          {{ ideal_wake - 6 * 90 * 60 - 25 * 60 }}
        '';
        # In normal operation, preserve real elapsed spacing from helper state changes.
        # In hidden test ticks, use the phase target timestamps so replaying 21:50 →
        # 22:00 → 22:15 immediately exercises the same lifecycle order without
        # waiting real minutes between debug events.
        get_ready_done_ts = ''
          {%- if trigger.id == 'test_tick' -%}
            {%- set raw_alarm = states('${edmund.nextAlarm}') -%}
            {%- set test_now = trigger.event.data.now if trigger.event.data.now is defined else none -%}
            {%- set base_now = as_datetime(test_now) if test_now else now() -%}
            {%- set wake = base_now + timedelta(days=1) -%}
            {%- set weekend = wake.isoweekday() in [6, 7] -%}
            {%- set fallback = as_timestamp(wake.replace(hour=(8 if weekend else 7), minute=(0 if weekend else 45), second=0, microsecond=0)) -%}
            {%- set latest_wake = as_timestamp(raw_alarm, fallback) if raw_alarm not in ['unknown', 'unavailable', 'none', ""] else fallback -%}
            {%- set ideal_wake = latest_wake - 30 * 60 -%}
            {{ ideal_wake - 6 * 90 * 60 - 25 * 60 }}
          {%- else -%}
            {{ states.input_boolean.get_ready_for_bed_done.last_changed.timestamp() }}
          {%- endif -%}
        '';
        goodnight_done_ts = ''
          {%- if trigger.id == 'test_tick' -%}
            {%- set raw_alarm = states('${edmund.nextAlarm}') -%}
            {%- set test_now = trigger.event.data.now if trigger.event.data.now is defined else none -%}
            {%- set base_now = as_datetime(test_now) if test_now else now() -%}
            {%- set wake = base_now + timedelta(days=1) -%}
            {%- set weekend = wake.isoweekday() in [6, 7] -%}
            {%- set fallback = as_timestamp(wake.replace(hour=(8 if weekend else 7), minute=(0 if weekend else 45), second=0, microsecond=0)) -%}
            {%- set latest_wake = as_timestamp(raw_alarm, fallback) if raw_alarm not in ['unknown', 'unavailable', 'none', ""] else fallback -%}
            {%- set ideal_wake = latest_wake - 30 * 60 -%}
            {{ ideal_wake - 6 * 90 * 60 - 15 * 60 }}
          {%- else -%}
            {{ states.input_boolean.goodnight_done.last_changed.timestamp() }}
          {%- endif -%}
        '';
        active_key = "{{ states('input_text.sleep_schedule_key') }}";
        # Do not reference sibling `schedule_key` here: HA renders automation
        # variables independently. If this accidentally evaluates truthy on
        # every 5-minute tick, the helper booleans reset and notifications repeat.
        is_new_schedule = ''
          {%- set raw_alarm = states('${edmund.nextAlarm}') -%}
          {%- set test_now = trigger.event.data.now if trigger.id == 'test_tick' and trigger.event.data.now is defined else none -%}
          {%- set base_now = as_datetime(test_now) if test_now else now() -%}
          {%- set wake = base_now + timedelta(days=1) -%}
          {%- set weekend = wake.isoweekday() in [6, 7] -%}
          {%- set fallback = as_timestamp(wake.replace(hour=(8 if weekend else 7), minute=(0 if weekend else 45), second=0, microsecond=0)) -%}
          {%- if raw_alarm not in ['unknown', 'unavailable', 'none', ""] -%}
            {{ states('input_text.sleep_schedule_key') != raw_alarm }}
          {%- else -%}
            {{ states('input_text.sleep_schedule_key') != ('default:' ~ (fallback | timestamp_custom('%Y-%m-%dT%H:%M:%S%z', true))) }}
          {%- endif -%}
        '';
      };
      action = [
        {
          "if" = [
            {
              condition = "template";
              value_template = "{{ is_new_schedule }}";
            }
          ];
          "then" = [
            {
              action = "input_text.set_value";
              target.entity_id = "input_text.sleep_schedule_key";
              data.value = "{{ schedule_key }}";
            }
            {
              action = "input_boolean.turn_off";
              target.entity_id = [
                "input_boolean.winding_down_done"
                "input_boolean.get_ready_for_bed_done"
                "input_boolean.goodnight_done"
                "input_boolean.sleep_done"
              ];
            }
          ];
        }
        {
          choose = [
            {
              # Never skip Get Ready for Bed while the house is not already in
              # Good Night. If someone is already in bed, do not re-run prep
              # scenes that can bring living-space lights back up.
              conditions = sharedSleepConditions ++ [
                {
                  condition = "template";
                  value_template = "{{ is_state('input_boolean.goodnight', 'off') and now_ts | float >= get_ready_ts | float and is_state('input_boolean.get_ready_for_bed_done', 'off') }}";
                }
              ];
              sequence = [
                {
                  action = "script.turn_on";
                  target.entity_id = "script.get_ready_for_bed";
                }
                # Set the phase helper explicitly before notifying so the
                # 5-minute homeostasis loop cannot send repeated nudges if the
                # script is still running or fails before updating the helper.
                {
                  action = "input_boolean.turn_on";
                  target.entity_id = "input_boolean.get_ready_for_bed_done";
                }
                {
                  action = "${edmund.notify}";
                  data = {
                    title = "Bedtime";
                    message = "Start bedtime prep. Good Night target is {{ goodnight_ts | timestamp_custom('%-I:%M %p', true) }}.";
                    data = {
                      tag = "edmund-bedtime";
                      live_update = true;
                      critical_text = "Get Ready";
                      progress = 1;
                      progress_max = 3;
                      notification_icon = "mdi:bed-clock";
                      # Use the light palette tone against the dark Live Activity.
                      notification_icon_color = notificationPalette.home.color;
                    };
                  };
                }
              ];
            }
            {
              conditions = sharedSleepConditions ++ [
                {
                  condition = "template";
                  value_template = "{{ is_state('input_boolean.get_ready_for_bed_done', 'on') and now_ts | float >= goodnight_ts | float and now_ts | float >= get_ready_done_ts | float + 600 and is_state('input_boolean.goodnight_done', 'off') }}";
                }
              ];
              sequence = [
                {
                  action = "script.turn_on";
                  target.entity_id = "script.goodnight";
                }
                {
                  action = "${edmund.notify}";
                  data = {
                    title = "Bedtime";
                    message = "Time to get in bed. Sleep target is {{ sleep_ts | timestamp_custom('%-I:%M %p', true) }} for {{ ideal_wake_ts | timestamp_custom('%-I:%M %p', true) }}–{{ alarm_ts | timestamp_custom('%-I:%M %p', true) }} smart wake window.";
                    data = {
                      tag = "edmund-bedtime";
                      live_update = true;
                      critical_text = "Good Night";
                      progress = 2;
                      progress_max = 3;
                      notification_icon = "mdi:bed";
                      notification_icon_color = notificationPalette.home.color;
                    };
                  };
                }
                # Future: also notify Monica when her alarm/presence path is added.
                # { action = "notify.mobile_app_monicas_iphone"; data = { title = "🛏️ Good Night"; message = "Time to get in bed."; }; }
              ];
            }
            {
              conditions = sharedSleepConditions ++ [
                {
                  condition = "template";
                  value_template = "{{ is_state('input_boolean.goodnight_done', 'on') and now_ts | float >= sleep_ts | float and now_ts | float >= goodnight_done_ts | float + 900 and is_state('input_boolean.sleep_done', 'off') }}";
                }
              ];
              sequence = [
                {
                  action = "script.turn_on";
                  target.entity_id = "script.sleep";
                }
                {
                  action = edmund.notify;
                  data = {
                    title = "Bedtime";
                    message = "Time to sleep. Smart wake window: {{ ideal_wake_ts | timestamp_custom('%-I:%M %p', true) }}–{{ alarm_ts | timestamp_custom('%-I:%M %p', true) }}.";
                    data = {
                      tag = "edmund-bedtime";
                      live_update = true;
                      critical_text = "Sleep";
                      progress = 3;
                      progress_max = 3;
                      notification_icon = "mdi:sleep";
                      notification_icon_color = notificationPalette.success.color;
                    };
                  };
                }
              ];
            }
            {
              # Skip Winding Down if we are already at/past Get Ready, or if
              # Good Night is already active from a manual/in-bed path.
              conditions = [
                {
                  condition = "template";
                  value_template = "{{ is_state('input_boolean.goodnight', 'off') and now_ts | float >= winding_down_ts | float and now_ts | float < get_ready_ts | float and is_state('input_boolean.winding_down_done', 'off') }}";
                }
              ];
              sequence = [
                {
                  action = "scene.turn_on";
                  target.entity_id = "scene.winding_down";
                }
                {
                  action = "input_boolean.turn_on";
                  target.entity_id = "input_boolean.winding_down_done";
                }
                {
                  action = edmund.notify;
                  data = {
                    title = "Bedtime";
                    message = "Winding down. Start bedtime prep at {{ get_ready_ts | timestamp_custom('%-I:%M %p', true) }}.";
                    data = {
                      tag = "edmund-bedtime";
                      live_update = true;
                      critical_text = "Wind Down";
                      progress = 0;
                      progress_max = 3;
                      notification_icon = "mdi:weather-night";
                      notification_icon_color = notificationPalette.home.color;
                    };
                  };
                }
              ];
            }
          ];
        }
      ];
    }

    {
      alias = "Clear Bedtime Live Activity";
      id = "clear_bedtime_live_activity";
      mode = "single";
      trigger = {
        platform = "time";
        at = "00:00:00";
      };
      action = {
        action = edmund.notify;
        data = {
          message = "clear_notification";
          data.tag = "edmund-bedtime";
        };
      };
    }

    {
      alias = "BUSY Bar Bedtime Progress";
      id = "busy_bar_bedtime_progress";
      description = "Show a countdown and framed six-minute checkpoints before the alarm-relative in-bed target";
      mode = "restart";
      # The mirror countdown owns the display until its twelve minutes end.
      condition = {
        condition = "not";
        conditions = [
          {
            condition = "state";
            entity_id = "timer.mirror_bedtime";
            state = "active";
          }
        ];
      };
      trigger = busyBarEveningTickTriggers ++ [
        {
          platform = "state";
          entity_id = "timer.mirror_bedtime";
          to = "idle";
        }
        {
          platform = "state";
          entity_id = edmund.nextAlarm;
        }
        {
          platform = "state";
          entity_id = edmund.presence;
        }
        {
          platform = "state";
          entity_id = "input_boolean.goodnight_done";
        }
        {
          platform = "state";
          entity_id = "input_boolean.sleep_done";
        }
        {
          platform = "homeassistant";
          event = "start";
          id = "startup";
        }
        {
          platform = "time";
          at = "00:00:00";
          id = "midnight_clear";
        }
        {
          platform = "event";
          event_type = "busy_bar_bedtime_test_tick";
          id = "test_tick";
        }
      ];
      variables = {
        in_bed_ts = ''
          {%- set test_target = trigger.event.data.target if trigger.id == 'test_tick' and trigger.event.data.target is defined else none -%}
          {%- if test_target -%}
            {{ as_timestamp(as_datetime(test_target)) }}
          {%- else -%}
            {%- set raw_alarm = states('${edmund.nextAlarm}') -%}
            {%- set base_now = now() -%}
            {%- set wake = base_now + timedelta(days=1) -%}
            {%- set weekend = wake.isoweekday() in [6, 7] -%}
            {%- set fallback = as_timestamp(wake.replace(hour=(8 if weekend else 7), minute=(0 if weekend else 45), second=0, microsecond=0)) -%}
            {%- set latest_wake = as_timestamp(raw_alarm, fallback) if raw_alarm not in ['unknown', 'unavailable', 'none', ""] else fallback -%}
            {%- set ideal_wake = latest_wake - 30 * 60 -%}
            {{ ideal_wake - 6 * 90 * 60 - 15 * 60 }}
          {%- endif -%}
        '';
        now_ts = ''
          {%- set test_now = trigger.event.data.now if trigger.id == 'test_tick' and trigger.event.data.now is defined else none -%}
          {%- set base_now = as_datetime(test_now) if test_now else now() -%}
          {{ as_timestamp(base_now) }}
        '';
      };
      action = [
        {
          variables = {
            filled_count = ''
              {%- set elapsed_steps = (((now_ts | float) - (in_bed_ts | float - 1800)) / 360) | int -%}
              {{ 0 if elapsed_steps < 0 else 5 if elapsed_steps > 5 else elapsed_steps }}
            '';
          };
        }
        {
          choose = [
            {
              conditions = [
                {
                  condition = "or";
                  conditions = [
                    {
                      condition = "trigger";
                      id = "test_tick";
                    }
                    {
                      condition = "state";
                      entity_id = edmund.presence;
                      state = "home";
                    }
                  ];
                }
                {
                  condition = "template";
                  value_template = "{{ now_ts | float >= in_bed_ts | float - 1800 and now_ts | float <= in_bed_ts | float }}";
                }
                {
                  condition = "state";
                  entity_id = "input_boolean.goodnight_done";
                  state = "off";
                }
                {
                  condition = "state";
                  entity_id = "input_boolean.sleep_done";
                  state = "off";
                }
              ];
              sequence = [
                {
                  action = "rest_command.busy_bar_bedtime_draw";
                  continue_on_error = true;
                  data = {
                    target_ts = "{{ in_bed_ts | int }}";
                    filled_count = "{{ filled_count | int }}";
                  };
                }
              ];
            }
          ];
          default = [
            {
              action = "rest_command.busy_bar_bedtime_clear";
              continue_on_error = true;
            }
          ];
        }
      ];
    }

  ]);
}
