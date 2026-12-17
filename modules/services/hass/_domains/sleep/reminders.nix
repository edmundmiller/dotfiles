{ lib, ... }:
let
  inherit (import ../../_lib.nix) ensureEnabled;
  defaultTarget = "22:00:00";
  edmund = {
    id = "edmund";
    person = "person.edmund_miller";
    lead = 10;
  };
  people = [
    edmund
    {
      id = "monica";
      person = "person.moni";
      lead = 25;
    }
  ];
  atHome =
    p: "(is_state('${p.person}', 'home') or is_state('sensor.${p.id}s_iphone_ssid', 'Aviato'))";
  phone = p: "notify.mobile_app_${p.id}s_iphone";
  marker = p: "input_text.${p.id}_bedtime_cue";
  inBed = p: "input_text.${p.id}_in_bed_at";
  clear = p: tag: {
    action = phone p;
    continue_on_error = true;
    data = {
      message = "clear_notification";
      data.tag = "${p.id}-${tag}";
    };
  };
  # Each branch reads only its own delivery marker. A slow phone cannot hold up the other.
  remind = p: {
    sequence = [
      {
        variables = {
          location = "{{ 'home' if ${atHome p} else states('${p.person}') }}";
          previous = "{{ states('${marker p}') }}";
          checked_in = "{{ as_timestamp(states('${inBed p}'), 0) >= as_timestamp(today_at('12:00')) }}";
          prep = "{{ target - ${toString p.lead} * 60 }}";
        };
      }
      {
        variables.step = ''
          {% if finished or checked_in %}4
          {% elif clock >= target + 900 %}3
          {% elif clock >= target %}2
          {% elif clock >= prep %}1
          {% else %}0{% endif %}
        '';
      }
      {
        variables = {
          cue = "{{ night ~ ':' ~ step ~ (':quiet' if location in ['unknown','unavailable'] and step in [1,2] else '') }}";
          message = ''
            {% if step == 0 %}Start getting ready at {{ prep | timestamp_custom('%-I:%M %p') }}. In bed by {{ bed_time }}.
            {% elif step == 1 and prepared %}Bedtime routine started. In bed by {{ bed_time }}.
            {% elif step == 1 %}Start getting ready. In bed by {{ bed_time }}.
            {% elif step == 2 %}Time to get in bed. Aim to sleep by {{ (target + 900) | timestamp_custom('%-I:%M %p') }}.
            {% else %}Time to sleep. Good night.{% endif %}
          '';
        };
      }
      {
        condition = "template";
        value_template = ''
          {{ previous != cue and previous != night ~ ':' ~ step and previous != night ~ ':4'
             and (step == 4 or location in ['home','unknown','unavailable'])
             and (step != 4 or previous.startswith(night ~ ':')) }}
        '';
      }
      {
        "if" = "{{ step == 4 }}";
        "then" = [
          (clear p "bedtime")
          (clear p "bedtime-alert")
        ];
        "else" = [
          {
            "if" = ''
              {{ location == 'home' and (step == 2 or
                  (step == 1 and not prepared)) and not (trigger.id == 'arrival' and trigger.entity_id == '${p.person}' and clock > target) }}
            '';
            "then" = [
              {
                action = phone p;
                continue_on_error = true;
                data = {
                  title = "{{ 'Get ready for bed' if step == 1 else 'Time to get in bed' }}";
                  message = "{{ message }}";
                  data = {
                    tag = "${p.id}-bedtime-alert";
                    push = {
                      interruption-level = "time-sensitive";
                      sound = "default";
                    };
                    actions = [
                      {
                        action = "bedtime:${p.id}:{{ cue }}";
                        title = "{{ 'Start bedtime routine' if step == 1 else 'Good Night' }}";
                        authenticationRequired = true;
                      }
                    ];
                  };
                };
              }
            ];
            "else" = [ (clear p "bedtime-alert") ];
          }
          {
            action = phone p;
            continue_on_error = true;
            data = {
              title = "Bedtime";
              message = "{{ message }}";
              data = {
                tag = "${p.id}-bedtime";
                live_update = true;
                critical_text = "{{ ['Wind Down', 'Get Ready', 'Good Night', 'Sleep'][step] }}";
                progress = "{{ step }}";
                progress_max = 3;
              };
            };
          }
        ];
      }
      {
        action = "input_text.set_value";
        target.entity_id = marker p;
        data.value = "{{ cue }}";
      }
    ];
  };
  checkIn = p: {
    alias = "Bedtime Check In - ${p.id}";
    id = "${p.id}_bedtime_check_in";
    trigger = {
      platform = "event";
      event_type = "bedtime_check_in";
      event_data.person = p.id;
    };
    condition = [
      {
        condition = "time";
        after = "20:00:00";
        before = "04:00:00";
      }
      {
        condition = "template";
        value_template = ''
          {% set start = today_at('04:00') %}
          {{ as_timestamp(states('${inBed p}'), 0) < as_timestamp(start if now() >= start else start - timedelta(days=1)) }}
        '';
      }
    ];
    action = [
      {
        action = "input_text.set_value";
        target.entity_id = inBed p;
        data.value = "{{ now().isoformat() }}";
      }
    ]
    ++ lib.optional (p.id == "monica") {
      action = "timer.cancel";
      target.entity_id = "timer.mirror_bedtime";
    };
  };
in
{
  services.home-assistant.config = {
    input_datetime.shared_bedtime = {
      name = "Shared in-bed target";
      has_date = false;
      has_time = true;
    };
    input_text = {
      bedtime_target.name = "Tonight's in-bed target";
      edmund_bedtime_cue.name = "Edmund bedtime cue";
      monica_bedtime_cue.name = "Monica bedtime cue";
      edmund_in_bed_at.name = "Edmund in bed at";
    };
    automation = lib.mkAfter (
      ensureEnabled (
        map checkIn people
        ++ [
          # An initial value on input_datetime would overwrite the user's time on restart.
          {
            alias = "Initialize shared bedtime";
            id = "initialize_shared_bedtime";
            trigger = {
              platform = "homeassistant";
              event = "start";
            };
            condition = {
              condition = "state";
              entity_id = "input_datetime.shared_bedtime";
              state = "00:00:00";
            };
            action = {
              action = "input_datetime.set_datetime";
              target.entity_id = "input_datetime.shared_bedtime";
              data.time = defaultTarget;
            };
          }
          {
            alias = "Personal bedtime reminders";
            id = "personal_bedtime_reminders";
            mode = "queued";
            trigger = [
              {
                platform = "time_pattern";
                minutes = "/1";
              }
              {
                platform = "homeassistant";
                event = "start";
              }
              {
                platform = "state";
                entity_id = map (p: p.person) people;
                to = "home";
                id = "arrival";
              }
              {
                platform = "state";
                entity_id = map inBed people ++ [
                  "scene.sleep"
                  "scene.good_night"
                  "scene.get_ready_for_bed"
                  "input_datetime.shared_bedtime"
                  "sensor.edmund_s_eight_sleep_side_next_alarm"
                ];
                to = null;
              }
              {
                platform = "event";
                event_type = "mobile_app_notification_action";
                id = "button";
              }
            ];
            condition = [
              {
                condition = "time";
                after = "20:00:00";
                before = "00:00:00";
              }
            ];
            action = [
              {
                variables = {
                  clock = "{{ as_timestamp(now()) }}";
                  night = "{{ now().date().isoformat() }}";
                };
              }
              {
                variables = {
                  target = ''
                    {% set saved = as_timestamp(states('input_text.bedtime_target'), 0) %}
                    {% set alarm = as_timestamp(states('sensor.edmund_s_eight_sleep_side_next_alarm'), 0) - 585 * 60 %}
                    {% set earliest = as_timestamp(today_at('20:45')) %}
                    {% set latest = as_timestamp(today_at('23:44')) %}
                    {% set setting = states('input_datetime.shared_bedtime') %}
                    {% set fallback = as_timestamp(today_at(setting if '20:45:00' <= setting <= '23:44:00' else '${defaultTarget}')) %}
                    {% if earliest <= saved <= latest and clock >= saved - 2700 %}{{ saved }}
                    {% elif ${atHome edmund} and earliest <= alarm <= latest %}{{ alarm }}
                    {% elif earliest <= saved <= latest and trigger.entity_id | default("") != 'input_datetime.shared_bedtime' %}{{ saved }}
                    {% else %}{{ fallback }}{% endif %}
                  '';
                  finished = ''
                    {{ [as_timestamp(states('scene.sleep'), 0), as_timestamp(states('scene.good_night'), 0)] | max >= as_timestamp(today_at('12:00')) }}
                  '';
                  prepared = "{{ as_timestamp(states('scene.get_ready_for_bed'), 0) >= as_timestamp(today_at('12:00')) }}";
                };
              }
              {
                "if" = "{{ target != as_timestamp(states('input_text.bedtime_target'), 0) }}";
                "then" = [
                  {
                    action = "input_text.set_value";
                    target.entity_id = "input_text.bedtime_target";
                    data.value = "{{ target | timestamp_local }}";
                  }
                ];
              }
              {
                condition = "template";
                value_template = "{{ clock >= target - 2700 }}";
              }
              { variables.bed_time = "{{ target | timestamp_custom('%-I:%M %p') }}"; }
              {
                "if" = "{{ trigger.id == 'button' }}";
                "then" = [
                  {
                    choose = map (p: {
                      conditions = ''
                        {{ not finished and ${atHome p}
                           and as_timestamp(states('${inBed p}'), 0) < as_timestamp(today_at('12:00'))
                           and trigger.event.data.action | default("") == 'bedtime:${p.id}:' ~ states('${marker p}') }}
                      '';
                      sequence = [
                        {
                          choose = [
                            {
                              conditions = "{{ not prepared and clock < target and is_state('${marker p}', night ~ ':1') }}";
                              sequence = [ { action = "script.get_ready_for_bed"; } ];
                            }
                            {
                              conditions = "{{ target <= clock < target + 900 and is_state('${marker p}', night ~ ':2') }}";
                              sequence = [ { action = "script.goodnight"; } ];
                            }
                          ];
                        }
                      ];
                    }) people;
                  }
                ];
              }
              { parallel = map remind people; }
            ];
          }
          {
            alias = "Clear Bedtime Live Activity";
            id = "clear_bedtime_live_activity";
            trigger = {
              platform = "time";
              at = "00:00:00";
            };
            action = lib.concatMap (p: [
              (clear p "bedtime")
              (clear p "bedtime-alert")
            ]) people;
          }
        ]
      )
    );
  };
}
