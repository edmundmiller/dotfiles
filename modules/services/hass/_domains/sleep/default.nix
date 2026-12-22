# Sleep domain — circadian cues, shared Sleep Focus routines, manual/voice controls
#
# Owns the full sleep/wake lifecycle:
#   - input_boolean.goodnight (night mode toggle)
#   - input_boolean.edmund_awake / monica_awake (wake detection)
#   - Circadian phase helpers (applied once per alarm schedule)
#   - Scenes: Winding Down → Get Ready for Bed → Good Night → Sleep → Good Morning
#   - Automations: circadian homeostasis, guarded wake detection, 8Sleep dismissal
#
# Alarm-driven flow (see modules/services/hass/docs/adr/0001-*):
#   Winding Down      ← Sleep - 60 minutes (soft circadian cueing)
#   Get Ready for Bed ← Good Night - 10 minutes
#   Good Night        ← Sleep - 15 minutes (fall-asleep buffer)
#   Sleep             ← Eight Sleep ideal wake - 6 × 90-minute cycles
#
# Homeostasis checks run every 5 minutes between 8 PM and midnight when
# Edmund is home. Each phase is applied once per next-alarm schedule.
#
# Apple / 8Sleep integration:
#   iOS next-alarm sensor sync is declaratively disabled; no passive iPhone alarm entity exists.
#   Named Sleep Focus exits stop each person's 8Sleep side independently.
#   focus.nix owns shared routines after everyone at home changes Sleep Focus.
#
# Entity name notes (verify in HA dev tools > States if IDs change):
#   8Sleep service target: sensor.edmund_s_eight_sleep_side_sleep_stage
#   8Sleep next alarm: sensor.edmund_s_eight_sleep_side_next_alarm (timestamp)
#   8Sleep next alarm switch: switch.edmund_s_eight_sleep_side_next_alarm
#   iPhone focus name: sensor.edmunds_iphone_focus_name (Sleep / Work)
#
# Wake heuristics cannot tell whether someone intends to sleep in. Only explicit
# named Sleep Focus transitions or manual/voice requests can run Good Morning.
{
  lib,
  ...
}:
let
  inherit (import ../../_lib.nix) ensureEnabled notificationPalette;

  sleepLights = [
    "light.kitchen_trashcan"
    "light.kitchen_dishwasher"
    "light.essentials_a19_a60_3"
    "light.essentials_a19_a60_4"
    "light.essentials_a19_a60_5"
    "light.living_room_couch_lamp"
    "light.nanoleaf_multicolor_hd_ls"
    "light.smart_night_light_w"
  ];
  waitForLightsOff = {
    wait_template = "{{ sleep_lights | reject('is_state', 'off') | list | count == 0 }}";
    timeout.seconds = 5;
    continue_on_timeout = false;
  };
  stillBedtime = {
    condition = "state";
    entity_id = "input_boolean.goodnight";
    state = "on";
  };
  retrySleepLights = {
    "if" = "{{ sleep_lights | select('is_state', 'on') | list | count > 0 }}";
    "then" = [
      {
        action = "light.turn_off";
        target.entity_id = "{{ sleep_lights | select('is_state', 'on') | list }}";
      }
    ];
  };

  bedtimePhones = [
    "notify.mobile_app_edmunds_iphone"
    "notify.mobile_app_monicas_iphone"
  ];

  # One routine per night, including scans after midnight. No reset job needed.
  monicaRoutineNightStart = ''
    {% set start = today_at('04:00') %}
    {{ as_timestamp(start - timedelta(days=1) if now() < start else start) }}
  '';

  # ── Per-person entity config ───────────────────────────────────────────
  edmund = {
    name = "Edmund";
    id = "edmund";

    # Reliable composite helper owned by this module; true when 8Sleep still
    # indicates bed activity even if raw cloud presence drops out.
    bedPresence = "binary_sensor.edmund_bed_presence_reliable";

    # Raw Eight Sleep entities. Presence is flaky after cloud sessions end;
    # bed_state_type and heart_rate are used to keep bed-presence tracking sane.
    rawBedPresence = "binary_sensor.edmund_s_eight_sleep_side_bed_presence";
    bedStateType = "sensor.edmund_s_eight_sleep_side_bed_state_type";
    heartRate = "sensor.edmund_s_eight_sleep_side_heart_rate";

    # Named Focus reporting distinguishes Sleep from Work for Eight Sleep shutoff.
    # Keep heuristic wake flags separate from shared Focus readiness.
    sleepFocusExit = {
      entity_id = "sensor.edmunds_iphone_focus_name";
      from = "Sleep";
      not_to = [
        "unknown"
        "unavailable"
      ];
    };
    battery = "sensor.edmunds_iphone_battery_state";
    activity = "sensor.edmunds_iphone_activity";
    updateTrigger = "sensor.edmunds_iphone_last_update_trigger";

    # Sleep-domain helper tracking whether wake heuristics saw Edmund awake.
    awake = "input_boolean.edmund_awake";

    # Eight Sleep alarm/service entities. sleepStage is the service target for
    # eight_sleep.set_one_off_alarm / dismiss_alarm / side_off calls.
    alarmSwitch = "switch.edmund_s_eight_sleep_side_next_alarm";
    sleepStage = "sensor.edmund_s_eight_sleep_side_sleep_stage";
  };

  monica = {
    name = "Monica";
    id = "monica";

    # Reliable composite helper owned by this module; same semantics as Edmund.
    bedPresence = "binary_sensor.monica_bed_presence_reliable";

    # Raw Eight Sleep entities.
    rawBedPresence = "binary_sensor.monica_s_eight_sleep_side_bed_presence";
    bedStateType = "sensor.monica_s_eight_sleep_side_bed_state_type";
    heartRate = "sensor.monica_s_eight_sleep_side_heart_rate";

    # Both phones now have a named Sleep Focus filter.
    sleepFocusExit = {
      entity_id = "sensor.monicas_iphone_focus_name";
      from = "Sleep";
      not_to = [
        "unknown"
        "unavailable"
      ];
    };
    battery = "sensor.monicas_iphone_battery_state";
    activity = "sensor.monicas_iphone_activity";
    updateTrigger = "sensor.monicas_iphone_last_update_trigger";

    # Sleep-domain helper tracking whether wake heuristics saw Monica awake.
    awake = "input_boolean.monica_awake";

    # Eight Sleep alarm/service entities.
    alarmSwitch = "switch.monica_s_eight_sleep_side_next_alarm";
    sleepStage = "sensor.monica_s_eight_sleep_side_sleep_stage";
  };

  windingDownLights = {
    "light.kitchen_trashcan" = "off"; # Trashcan
    "light.kitchen_dishwasher" = "off"; # Dishwasher
    "light.essentials_a19_a60_3" = {
      state = "on";
      brightness = 90;
      color_temp_kelvin = 2700;
    }; # Left Night Stand
    "light.essentials_a19_a60_4" = {
      state = "on";
      brightness = 90;
      color_temp_kelvin = 2700;
    }; # Right Nightstand
    "light.essentials_a19_a60_5" = {
      state = "on";
      brightness = 115;
      color_temp_kelvin = 2700;
    }; # Wall Lamp
    "light.living_room_couch_lamp" = {
      state = "on";
      brightness = 115;
      color_temp_kelvin = 2700;
    }; # Couch Lamp
    "light.nanoleaf_multicolor_hd_ls" = "off"; # Edmund Desk
  };

  # Reliable bed presence: bed_state_type active OR (raw presence ON AND HR available)
  # Survives cloud session ending early because bed_state_type persists.
  mkReliableBedPresence = p: {
    name = "${p.name} Bed Presence Reliable";
    unique_id = "${p.id}_bed_presence_reliable";
    icon = "mdi:bed";
    device_class = "occupancy";
    # bed_state_type != 'off' means Eight Sleep thinks someone is in bed
    # Raw presence OR heart rate available as fallback confirmation
    state = ''
      {{ states('${p.bedStateType}') not in ['off', 'unknown', 'unavailable']
         or (is_state('${p.rawBedPresence}', 'on')
             and states('${p.heartRate}') not in ['unknown', 'unavailable', '0']) }}
    '';
    # Only update every 30s — avoids flapping on sensor update boundaries
    delay_off.seconds = 30;
  };

  # ── Automation generators ──────────────────────────────────────────────

  # Sleep Focus off 6–9am → cancel 8Sleep alarm, turn off side
  mkSleepFocusOff = p: {
    alias = "Sleep Focus Off - Stop ${p.name} 8Sleep";
    id = "sleep_focus_off_stop_${p.id}";
    description = "${p.name} turns off Sleep Focus 6–9am → cancel alarm, turn off bed";
    trigger = {
      platform = "state";
    }
    // p.sleepFocusExit;
    condition = [
      {
        condition = "time";
        after = "06:00:00";
        before = "09:00:00";
      }
      {
        condition = "state";
        entity_id = "input_boolean.goodnight";
        state = "on";
      }
    ];
    action = [
      # Cancel if not yet ringing
      {
        action = "switch.turn_off";
        target.entity_id = p.alarmSwitch;
      }
      # Stop heating/cooling
      {
        action = "eight_sleep.side_off";
        target.entity_id = p.sleepStage;
      }
    ];
  };

  # Wake detection only — mark per-person awake booleans.
  # Edmund's Focus is a gate, never a wake signal (including indirectly).
  mkWakeDetection = p: {
    alias = "${p.name} is awake";
    id = "${p.id}_awake_detection";
    trigger = [
      {
        # Composite sensor: stable, survives Eight Sleep cloud oddities
        platform = "state";
        entity_id = p.bedPresence;
        to = "off";
        "for".minutes = 2;
      }
      {
        # Raw Eight Sleep bed-presence can flap, but catches real wake-ups
        # earlier when bed_state_type lags. Require longer off duration.
        platform = "state";
        entity_id = p.rawBedPresence;
        to = "off";
        "for".minutes = 5;
      }
      {
        platform = "state";
        entity_id = p.battery;
        from = "Charging";
        to = "Not Charging";
      }
      {
        platform = "state";
        entity_id = p.activity;
        to = "Walking";
      }
      {
        platform = "template";
        value_template = "{{ states('${p.updateTrigger}') in ['Launch', 'Siri', 'Manual'] }}";
      }
    ]
    ++ lib.optional (p.id == "monica") ({ platform = "state"; } // p.sleepFocusExit);
    condition = [
      {
        condition = "time";
        after = "07:00:00";
        before = "12:00:00";
      }
      {
        condition = "state";
        entity_id = "input_boolean.goodnight";
        state = "on";
      }
      {
        condition = "state";
        entity_id = p.awake;
        state = "off";
      }
    ];
    action = [
      {
        action = "input_boolean.turn_on";
        target.entity_id = p.awake;
      }
    ];
  };

in
{
  imports = [
    ./wake_up_at.nix
    ./reminders.nix
    ./focus.nix
  ];

  services.home-assistant.config = {
    # ── Template sensors (reliable bed presence) ─────────────────────────
    # Composites that survive Eight Sleep cloud session ending prematurely.
    # See: https://github.com/lukas-clarke/eight_sleep/issues/114
    template = lib.mkAfter [
      {
        binary_sensor = [
          (mkReliableBedPresence edmund)
          (mkReliableBedPresence monica)
        ];
      }
      {
        trigger = {
          platform = "state";
          entity_id = "input_text.monica_in_bed_at";
          not_to = [
            "unknown"
            "unavailable"
            ""
          ];
        };
        variables.night_start = monicaRoutineNightStart;
        condition = [
          {
            condition = "template";
            value_template = ''
              {% set started = as_timestamp(states('input_text.monica_routine_started_at'), 0) %}
              {% set finished = as_timestamp(trigger.to_state.state, 0) %}
              {{ started >= night_start | float and finished >= started }}
            '';
          }
        ];
        sensor = [
          {
            name = "Monica Bedtime Routine Duration";
            unique_id = "monica_bedtime_routine_duration";
            device_class = "duration";
            unit_of_measurement = "min";
            state = ''
              {{ ((as_timestamp(trigger.to_state.state)
                   - as_timestamp(states('input_text.monica_routine_started_at'))) / 60) | round(2) }}
            '';
            attributes = {
              started_at = "{{ states('input_text.monica_routine_started_at') }}";
              completed_at = "{{ trigger.to_state.state }}";
              # Trigger sensor attributes restore across restarts. Compact Unix
              # seconds keep a full year below recorder's 16 KiB attribute limit.
              nightly_records = ''
                {% set started = as_timestamp(states('input_text.monica_routine_started_at')) | int %}
                {% set completed = as_timestamp(trigger.to_state.state) | int %}
                {% set records = this.attributes.get('nightly_records', [])
                   | selectattr('end', 'ge', completed - 365 * 86400)
                   | rejectattr('end', 'eq', completed) | list %}
                {{ records + [{'start': started, 'end': completed}] }}
              '';
            };
          }
        ];
      }
    ];
    # ── Input helpers (sleep/wake lifecycle) ──────────────────────────────
    # ISO timestamps restore across restarts and start unset, unlike input_datetime.
    input_text.monica_routine_started_at.name = "Monica Routine Started At";
    input_text.monica_in_bed_at.name = "Monica In Bed At";
    input_text.sleep_schedule_key = {
      name = "Sleep Schedule Key";
      icon = "mdi:calendar-clock";
    };

    timer.mirror_bedtime = {
      name = "Mirror Bedtime Countdown";
      duration = "00:12:00";
      restore = true;
    };

    input_boolean = {
      goodnight = {
        name = "Goodnight";
        icon = "mdi:weather-night";
      };
      edmund_awake = {
        name = "Edmund Awake";
        icon = "mdi:sleep-off";
      };
      monica_awake = {
        name = "Monica Awake";
        icon = "mdi:sleep-off";
      };
      winding_down_done = {
        name = "Winding Down Done";
        icon = "mdi:weather-night";
      };
      get_ready_for_bed_done = {
        name = "Get Ready For Bed Done";
        icon = "mdi:bed-clock";
      };
      goodnight_done = {
        name = "Good Night Done";
        icon = "mdi:bed";
      };
      sleep_done = {
        name = "Sleep Done";
        icon = "mdi:sleep";
      };
    };

    # ── Scenes ───────────────────────────────────────────────────────────
    scene = lib.mkAfter [
      # Passive circadian prelude. Internal only; not exposed to HomeKit.
      {
        name = "Winding Down";
        icon = "mdi:weather-night";
        entities = {
          "input_boolean.edmund_awake" = "off";
          "input_boolean.monica_awake" = "off";
          "cover.smartwings_window_covering" = "closed";
          "switch.adaptive_lighting_sleep_mode_living_space" = "off";
        }
        // windingDownLights;
      }

      # First active bedtime prep phase. Voice/HomeKit-facing.
      {
        name = "Get Ready for Bed";
        icon = "mdi:bed-clock";
        entities = {
          "input_boolean.goodnight" = "on";
          "input_boolean.edmund_awake" = "off";
          "input_boolean.monica_awake" = "off";
          "cover.smartwings_window_covering" = "closed";
          "switch.adaptive_lighting_sleep_mode_living_space" = "off";
        }
        // windingDownLights;
      }

      # In-bed settling phase. Retires old In Bed/Ignite naming.
      {
        name = "Good Night";
        icon = "mdi:bed";
        entities = {
          "input_boolean.goodnight" = "on";
          "switch.adaptive_lighting_sleep_mode_living_space" = "on";
          "switch.desk_monitor" = "off";
          "switch.desk_pop" = "off";
          "cover.smartwings_window_covering" = "closed";
          "light.kitchen_trashcan" = "off";
          "light.kitchen_dishwasher" = "off";
          "light.essentials_a19_a60_3" = "off";
          "light.essentials_a19_a60_4" = "off";
          "light.essentials_a19_a60_5" = "off";
          "light.living_room_couch_lamp" = "off";
          "light.nanoleaf_multicolor_hd_ls" = "off";
          "light.smart_night_light_w" = "off";
        };
      }

      # Final asleep state. Internal only; not exposed to HomeKit/webhooks.
      {
        name = "Sleep";
        icon = "mdi:sleep";
        entities = {
          "input_boolean.goodnight" = "on";
          "switch.desk_monitor" = "off";
          "switch.desk_pop" = "off";
          "switch.kitchen_dog_fountain" = "off";
          "switch.plant_glow_light" = "off";
          "switch.living_room_top_plant_light" = "off";
          "cover.smartwings_window_covering" = "closed";
        }
        // lib.genAttrs sleepLights (_: "off");
      }

      # Wake — end of sleep cycle. Resets schedule helpers for the next night.
      {
        name = "Good Morning";
        icon = "mdi:weather-sunny";
        entities = {
          "input_boolean.goodnight" = "off";
          "input_boolean.edmund_awake" = "off";
          "input_boolean.monica_awake" = "off";
          "input_boolean.winding_down_done" = "off";
          "input_boolean.get_ready_for_bed_done" = "off";
          "input_boolean.goodnight_done" = "off";
          "input_boolean.sleep_done" = "off";
          "input_text.sleep_schedule_key" = "";
          "cover.smartwings_window_covering" = {
            state = "open";
            current_position = 20;
          };
          "switch.kitchen_dog_fountain" = "on";
          "switch.plant_glow_light" = "on";
          "switch.living_room_top_plant_light" = "on";
          "switch.eve_energy_20ebu4101" = "off";
          "switch.adaptive_lighting_sleep_mode_living_space" = "off";
          "light.kitchen_trashcan" = "on";
          "light.kitchen_dishwasher" = "on";
          "light.essentials_a19_a60_5" = "on";
          "light.living_room_couch_lamp" = "on";
          "light.nanoleaf_multicolor_hd_ls" = "on";
        };
      }
    ];

    # ── Scripts ──────────────────────────────────────────────────────────
    script = lib.mkAfter {
      # Siri/HomeKit entrypoints. Sleep remains internal only.
      get_ready_for_bed = {
        alias = "Get Ready For Bed";
        icon = "mdi:bed-clock";
        sequence = [
          {
            action = "script.turn_off";
            target.entity_id = "script.good_morning";
          }
          {
            action = "scene.turn_on";
            target.entity_id = "scene.get_ready_for_bed";
          }
          {
            action = "script.tv_off_if_on";
          }
          {
            action = "input_boolean.turn_on";
            target.entity_id = "input_boolean.get_ready_for_bed_done";
          }
        ];
      };

      goodnight = {
        alias = "Good Night";
        icon = "mdi:bed";
        sequence = [
          {
            action = "script.turn_off";
            target.entity_id = "script.good_morning";
          }
          {
            action = "scene.turn_on";
            target.entity_id = "scene.good_night";
          }
          {
            action = "script.tv_off_if_on";
          }
          {
            action = "input_boolean.turn_on";
            target.entity_id = "input_boolean.goodnight_done";
          }
        ];
      };

      sleep = {
        alias = "Sleep";
        icon = "mdi:sleep";
        sequence = [
          {
            action = "script.turn_off";
            target.entity_id = "script.good_morning";
          }
          {
            action = "scene.turn_on";
            target.entity_id = "scene.sleep";
          }
          {
            action = "script.tv_off_if_on";
          }
          # Adaptive Lighting sends turn_on to bulbs still reporting on at the mode change.
          { variables.sleep_lights = sleepLights; }
          (waitForLightsOff // { continue_on_timeout = true; })
          stillBedtime
          retrySleepLights
          waitForLightsOff
          stillBedtime
          {
            action = "switch.turn_on";
            target.entity_id = "switch.adaptive_lighting_sleep_mode_living_space";
          }
          { delay.seconds = 5; }
          stillBedtime
          retrySleepLights
          waitForLightsOff
          stillBedtime
          {
            action = "input_boolean.turn_on";
            target.entity_id = "input_boolean.sleep_done";
          }
        ];
      };

      good_morning = {
        alias = "Good Morning";
        icon = "mdi:weather-sunny";
        mode = "restart";
        # Explicit manual/voice entrypoint. Automatic callers own their safety
        # conditions; Focus reports can remain stale across a phone Focus change.
        sequence = [
          {
            action = "scene.turn_on";
            target.entity_id = "scene.good_morning";
          }
          {
            parallel = [
              {
                sequence = [
                  { delay = "00:10:00"; }
                  {
                    condition = "state";
                    entity_id = "input_boolean.goodnight";
                    state = "off";
                  }
                  {
                    action = "switch.turn_on";
                    target.entity_id = [
                      "switch.desk_monitor"
                      "switch.desk_pop"
                    ];
                  }
                ];
              }
            ];
          }
        ];
      };

      # Monica voice-activates this to nudge Edmund to come to bed
      bedtime_nudge = {
        alias = "Bedtime Nudge";
        icon = "mdi:bed-clock";
        sequence = [
          {
            action = "notify.mobile_app_edmunds_iphone";
            data = {
              title = "🛏️ Bedtime";
              message = "Monica's heading to bed — time to wrap up!";
              data = notificationPalette.home // {
                notification_icon = "mdi:bed-clock";
              };
            };
          }
        ];
      };
    };

    # ── Automations ──────────────────────────────────────────────────────
    automation = lib.mkAfter (ensureEnabled [
      {
        alias = "Monica Mirror NFC - Get Ready for Bed";
        id = "monica_mirror_nfc_get_ready_for_bed";
        mode = "single";
        trigger = {
          platform = "tag";
          tag_id = "6eb25d1e-ef99-476e-a496-06181b2ec05e";
        };
        variables.night_start = monicaRoutineNightStart;
        # Morning face routines must not start bedtime prep.
        condition = [
          # Timing still works if scheduled prep already enabled bedtime mode.
          {
            condition = "template";
            value_template = ''
              {{ as_timestamp(states('input_text.monica_routine_started_at'), 0) < night_start | float
                 and as_timestamp(states('input_text.monica_in_bed_at'), 0) < night_start | float }}
            '';
          }
          {
            condition = "time";
            after = "20:00:00";
            before = "04:00:00";
          }
          {
            condition = "state";
            entity_id = "script.good_morning";
            state = "off";
          }
        ];
        action = [
          {
            action = "input_text.set_value";
            target.entity_id = "input_text.monica_routine_started_at";
            data.value = "{{ now().isoformat() }}";
          }
          {
            action = "timer.start";
            target.entity_id = "timer.mirror_bedtime";
          }
          {
            # Never re-light the room after another bedtime entrypoint ran.
            "if" = [
              {
                condition = "state";
                entity_id = "input_boolean.goodnight";
                state = "off";
              }
            ];
            "then" = [ { action = "script.get_ready_for_bed"; } ];
          }
          # Keep single mode occupied briefly to ignore duplicate scans.
          { delay = "00:00:10"; }
        ];
      }

      {
        alias = "Mirror Bedtime Countdown - Phones and BUSY Bar";
        id = "mirror_bedtime_countdown";
        mode = "queued";
        trigger = [
          {
            platform = "state";
            entity_id = "timer.mirror_bedtime";
            to = "active";
          }
          {
            platform = "event";
            event_type = "timer.finished";
            event_data.entity_id = "timer.mirror_bedtime";
            id = "finished";
          }
          {
            platform = "event";
            event_type = "timer.cancelled";
            event_data.entity_id = "timer.mirror_bedtime";
          }
          {
            platform = "homeassistant";
            event = "start";
          }
        ];
        action = [
          {
            choose = [
              {
                conditions = [
                  {
                    condition = "state";
                    entity_id = "timer.mirror_bedtime";
                    state = "active";
                  }
                ];
                sequence = [
                  {
                    variables.target_ts = "{{ as_timestamp(state_attr('timer.mirror_bedtime', 'finishes_at')) | int }}";
                  }
                  {
                    action = "rest_command.busy_bar_bedtime_clear";
                    continue_on_error = true;
                  }
                ]
                ++ map (notify: {
                  action = notify;
                  continue_on_error = true;
                  data = {
                    title = "Bedtime countdown";
                    message = "Moni started her face routine. Time to wrap up.";
                    data = {
                      tag = "mirror-bedtime";
                      live_update = true;
                      chronometer = true;
                      when = "{{ target_ts }}";
                      when_relative = false;
                      notification_icon = "mdi:toothbrush";
                      # Live Activities keep a dark Dynamic Island background.
                      notification_icon_color = notificationPalette.home.color;
                    };
                  };
                }) bedtimePhones
                ++ [
                  {
                    action = "rest_command.busy_bar_mirror_bedtime_draw";
                    continue_on_error = true;
                    data = {
                      target_ts = "{{ target_ts }}";
                      remaining_seconds = "{{ [1, [720, (target_ts | int - as_timestamp(now())) | int] | min] | max }}";
                    };
                  }
                ];
              }
            ];
            default =
              map (notify: {
                action = notify;
                continue_on_error = true;
                data = {
                  message = "clear_notification";
                  data.tag = "mirror-bedtime";
                };
              }) bedtimePhones
              ++ [
                {
                  action = "rest_command.busy_bar_mirror_bedtime_clear";
                  continue_on_error = true;
                }
                {
                  "if" = [
                    {
                      condition = "trigger";
                      id = "finished";
                    }
                  ];
                  "then" = map (notify: {
                    action = notify;
                    continue_on_error = true;
                    data = {
                      title = "Time to brush teeth";
                      message = "The 12-minute bedtime countdown is finished.";
                      data = notificationPalette.home // {
                        notification_icon = "mdi:toothbrush";
                      };
                    };
                  }) bedtimePhones;
                }
              ];
          }
        ];
      }

      {
        alias = "Monica Nightstand NFC - Record In Bed then Good Night";
        id = "monica_nightstand_nfc_goodnight";
        mode = "single";
        trigger = {
          platform = "tag";
          tag_id = "a394c0fe-467f-4a3d-8060-c1158b74d689";
        };
        variables.night_start = monicaRoutineNightStart;
        # Ignore accidental daytime scans; deliberate voice/manual use stays unrestricted.
        condition = [
          {
            condition = "time";
            after = "20:00:00";
            before = "04:00:00";
          }
          {
            condition = "state";
            entity_id = "script.good_morning";
            state = "off";
          }
        ];
        action = [
          {
            "if" = [
              {
                condition = "template";
                value_template = "{{ as_timestamp(states('input_text.monica_in_bed_at'), 0) >= night_start | float }}";
              }
            ];
            "then" = [ { action = "script.goodnight"; } ];
            "else" = [
              {
                action = "input_text.set_value";
                target.entity_id = "input_text.monica_in_bed_at";
                data.value = "{{ now().isoformat() }}";
              }
              {
                action = "timer.cancel";
                target.entity_id = "timer.mirror_bedtime";
              }
            ];
          }
          # Keep single mode occupied briefly to ignore duplicate scans.
          { delay = "00:00:10"; }
        ];
      }

      # Siri Shortcut webhooks. Sleep is deliberately not voice-facing.
      {
        alias = "Voice Webhook - Get Ready for Bed";
        id = "voice_webhook_get_ready_for_bed";
        trigger = {
          platform = "webhook";
          webhook_id = "ha_voice_00671127fbfa48e8afa9fe24bbf32b3e";
          allowed_methods = [ "POST" ];
          local_only = false;
        };
        action = [
          {
            action = "script.turn_on";
            target.entity_id = "script.get_ready_for_bed";
          }
        ];
      }
      {
        alias = "Voice Webhook - Goodnight";
        id = "voice_webhook_goodnight";
        trigger = {
          platform = "webhook";
          webhook_id = "ha_voice_5d3987a447ff4cb3bb5e9df5b9f072c6";
          allowed_methods = [ "POST" ];
          local_only = false;
        };
        action = [
          {
            action = "script.turn_on";
            target.entity_id = "script.goodnight";
          }
        ];
      }
      {
        alias = "Voice Webhook - Good Morning";
        id = "voice_webhook_good_morning";
        trigger = {
          platform = "webhook";
          webhook_id = "ha_voice_4ddb9377a08745e185cc5bbff25cc06a";
          allowed_methods = [ "POST" ];
          local_only = false;
        };
        action = [
          {
            action = "script.turn_on";
            target.entity_id = "script.good_morning";
          }
        ];
      }

      # Bedtime nudge webhook (Monica: "Hey Siri, I'm getting into bed")
      {
        alias = "Bedtime nudge";
        id = "bedtime_nudge_webhook";
        trigger = {
          platform = "webhook";
          webhook_id = "bedtime-nudge-monica";
          allowed_methods = [ "POST" ];
          local_only = true;
        };
        action = [
          {
            action = "script.bedtime_nudge";
          }
        ];
      }

      # White noise follows one continuous minute of bedtime audio on either
      # bedroom HomePod. Music Assistant's _2 entities report AirPlay playback;
      # the native entities remain idle/off. BookPlayer is reported as music,
      # so goodnight supplies intent rather than unreliable title/type metadata.
      {
        alias = "White noise after one minute of bedtime audio";
        id = "white_noise_with_bedtime_audiobook";
        mode = "single";
        trigger = [
          {
            platform = "template";
            value_template = ''
              {{ is_state('input_boolean.goodnight', 'on')
                 and (is_state('media_player.bathroom_nightstand_2', 'playing')
                      or is_state('media_player.window_nightstand_2', 'playing')) }}
            '';
            "for".minutes = 1;
          }
        ];
        condition = [
          {
            condition = "state";
            entity_id = "input_boolean.goodnight";
            state = "on";
          }
          {
            condition = "state";
            entity_id = "switch.eve_energy_20ebu4101";
            state = "off";
          }
        ];
        action = [
          {
            action = "switch.turn_on";
            target.entity_id = "switch.eve_energy_20ebu4101";
          }
        ];
      }

      # ── Apple / 8Sleep integration ─────────────────────────────────────

      # Kept declaratively disabled while we investigate whether there is a
      # usable iOS alarm bridge. iOS HA Companion does not currently expose the
      # Android-style `sensor.<phone>_next_alarm`; `sensor.edmunds_iphone_next_alarm`
      # is absent in this HA instance. If a Shortcut/helper bridge is added,
      # flip initial_state back to true and update the trigger/source entity.
      {
        alias = "Sync iPhone Alarm to 8Sleep";
        id = "sync_iphone_alarm_8sleep";
        initial_state = false;
        description = "Disabled: no passive iOS next-alarm entity currently exists";
        trigger = {
          platform = "state";
          entity_id = "sensor.edmunds_iphone_next_alarm";
        };
        condition = [
          {
            condition = "template";
            value_template = "{{ states('sensor.edmunds_iphone_next_alarm') not in ['unknown', 'unavailable', 'none'] }}";
          }
          {
            condition = "template";
            # Ignore alarms set for 11am or later — those aren't sleep alarms.
            value_template = "{{ (states('sensor.edmunds_iphone_next_alarm') | as_datetime | as_local).hour < 11 }}";
          }
        ];
        action = [
          {
            action = "eight_sleep.set_one_off_alarm";
            target.entity_id = "sensor.edmund_s_eight_sleep_side_sleep_stage";
            data = {
              time = "{{ (states('sensor.edmunds_iphone_next_alarm') | as_datetime | as_local).strftime('%H:%M:%S') }}";
              enabled = true;
              vibration_enabled = true;
              vibration_power_level = "50";
              thermal_enabled = false; # thermal wake handled by existing 8Sleep routine
            };
          }
        ];
      }

      # Per-person: Sleep Focus off 6–9am → cancel + dismiss 8Sleep alarm
      (mkSleepFocusOff edmund)
      (mkSleepFocusOff monica)

      # Keep wake tracking for other consumers, without activating Good Morning.
      (mkWakeDetection edmund)
      (mkWakeDetection monica)
    ]);
  };
}
