# Shared bedtime accepts physical occupancy or named Sleep Focus.
{ lib, ... }:
let
  inherit (import ../../_lib.nix) ensureEnabled;
  people = [
    {
      id = "edmund";
      name = "Edmund";
      person = "person.edmund_miller";
      phone = "edmunds_iphone";
    }
    {
      id = "monica";
      name = "Monica";
      person = "person.moni";
      phone = "monicas_iphone";
    }
  ];
  # A phone can retain a valid-looking state while offline. This is a bounded
  # freshness check, not proof of continuous connectivity. A Focus transition
  # itself counts as a report; ordinary Companion updates can also refresh it.
  sleepReadiness = presence: ''
    {% set ns = namespace(home=0, ready=true) %}
    {% set night = today_at('12:00') %}
    {% if now() < night %}{% set night = night - timedelta(days=1) %}{% endif %}
    {% for person, phone, helper in [
      ('person.edmund_miller', 'edmunds_iphone', 'input_select.edmund_sleep_focus_phase'),
      ('person.moni', 'monicas_iphone', 'input_select.monica_sleep_focus_phase')
    ] %}
      {% set presence = ${presence} %}
      {% if presence in ['unknown', 'unavailable', ""] %}
        {% set ns.ready = false %}
      {% elif presence == 'home' %}
        {% set ns.home = ns.home + 1 %}
        {% set focus = states['sensor.' ~ phone ~ '_focus_name'] %}
        {% set update = states['sensor.' ~ phone ~ '_last_update_trigger'] %}
        {% set tracked = states[helper] %}
        {% set reported = [as_timestamp(focus.last_reported, 0) if focus else 0,
                           as_timestamp(update.last_reported, 0)
                           if update and update.state not in ['unknown', 'unavailable'] else 0] | max %}
        {% if not focus or focus.state in ['unknown', 'unavailable']
              or now().timestamp() - reported > 900
              or not tracked or tracked.state != 'asleep'
              or as_timestamp(tracked.last_changed) < as_timestamp(night)
              or focus.state != 'Sleep' %}
          {% set ns.ready = false %}
        {% endif %}
      {% endif %}
    {% endfor %}
    {{ ns.home > 0 and ns.ready }}
  '';
  # The template sensor also serves the alarm scheduler and isn't reloaded
  # with automations. Check Wi-Fi directly in the shared Sleep automation.
  bedtimeReadiness = sleepReadiness "'home' if is_state('sensor.' ~ phone ~ '_ssid', 'Aviato') else states(person)";
  # Use actual occupancy, not bed_state_type (which can include preheating).
  # A side stuck on since yesterday cannot certify tonight's bedtime.
  bothInBed = {
    condition = "and";
    conditions = map (p: {
      condition = "template";
      value_template = ''
        {% set side = states.binary_sensor.${p.id}_s_eight_sleep_side_bed_presence %}
        {% set noon = today_at('12:00') %}
        {% set start = noon - timedelta(days=1) if now() < noon else noon %}
        {{ (is_state('${p.person}', 'home') or is_state('sensor.${p.phone}_ssid', 'Aviato'))
           and side is defined and side is not none and side.state == 'on'
           and start <= side.last_changed <= now() - timedelta(minutes=2) }}
      '';
    }) people;
  };
  # A newly observed Walking transition is best-effort bed-exit evidence, not
  # physical occupancy. Allow reports just before Focus because iOS batches them.
  morningReadiness = ''
    {% set ns = namespace(ready=true) %}
    {% for person, phone, id in [
      ('person.edmund_miller', 'edmunds_iphone', 'edmund'),
      ('person.moni', 'monicas_iphone', 'monica')
    ] %}
      {% set focus = states['sensor.' ~ phone ~ '_focus_name'] %}
      {% set phase = states['input_select.' ~ id ~ '_sleep_focus_phase'] %}
      {% set walked = as_timestamp(states('input_text.' ~ id ~ '_sleep_walking_at'), 0) %}
      {% if not is_state(person, 'home') or not focus
            or focus.state in ['unknown', 'unavailable', 'Sleep']
            or (focus.state == "" and focus.attributes.get('Is focused') != false)
            or not phase or phase.state != 'awake'
            or not (0 <= now().timestamp() - walked < 3600)
            or walked < as_timestamp(phase.last_changed, 0) - 120 %}
        {% set ns.ready = false %}
      {% endif %}
    {% endfor %}
    {{ ns.ready }}
  '';
in
{
  services.home-assistant.config = {
    input_select = builtins.listToAttrs (
      map (p: {
        name = "${p.id}_sleep_focus_phase";
        value = {
          name = "${p.name} Sleep Focus Phase";
          options = [
            "unverified"
            "asleep"
            "awake"
          ];
          # Do not restore an old Sleep session as fresh evidence after restart.
          initial = "unverified";
        };
      }) people
    );
    input_text =
      builtins.listToAttrs (
        map (p: {
          name = "${p.id}_sleep_walking_at";
          value = {
            name = "${p.name} Sleep Walking At";
            initial = "";
          };
        }) people
      )
      // {
        sleep_focus_last_sleep.name = "Sleep Focus Last Sleep Night";
        sleep_focus_last_morning.name = "Sleep Focus Last Morning Night";
      };
    template = lib.mkAfter [
      {
        binary_sensor =
          map
            (phase: {
              name = "Sleep Focus Everyone ${if phase == "asleep" then "Asleep" else "Awake"}";
              unique_id = "sleep_focus_everyone_${phase}";
              state = if phase == "asleep" then sleepReadiness "states(person)" else morningReadiness;
            })
            [
              "asleep"
              "awake"
            ];
      }
    ];
    automation = lib.mkAfter (
      ensureEnabled (
        map (p: {
          alias = "${p.name} - Track Named Sleep Focus and Walking";
          id = "${p.id}_track_sleep_focus";
          mode = "queued";
          trigger = [
            {
              platform = "state";
              entity_id = "sensor.${p.phone}_focus_name";
              # Null 'to' ignores attribute-only updates.
              to = null;
              id = "focus";
            }
            {
              platform = "state";
              entity_id = "sensor.${p.phone}_activity";
              to = null;
              id = "walking";
            }
            {
              platform = "state";
              entity_id = p.person;
              from = "home";
              id = "presence";
            }
            {
              platform = "state";
              entity_id = "input_boolean.goodnight";
              to = null;
              id = "night";
            }
          ];
          action = [
            {
              # Clear movement on a new Sleep session, invalid sensor data,
              # departure, or a night-mode change. Never revive old snapshots.
              "if" = [
                {
                  condition = "template";
                  value_template = ''
                    {{ trigger.id in ['presence', 'night'] or not trigger.from_state or not trigger.to_state
                       or trigger.to_state.state in ['unknown', 'unavailable']
                       or (trigger.id == 'focus' and
                           (trigger.to_state.state == 'Sleep' or
                            (trigger.to_state.state == "" and trigger.to_state.attributes.get('Is focused') != false))) }}
                  '';
                }
              ];
              "then" = [
                {
                  action = "input_text.set_value";
                  target.entity_id = "input_text.${p.id}_sleep_walking_at";
                  data.value = "";
                }
              ];
            }
            {
              choose = [
                {
                  conditions = [
                    {
                      condition = "trigger";
                      id = "walking";
                    }
                  ];
                  sequence = [
                    {
                      condition = "template";
                      value_template = ''
                        {{ trigger.from_state is not none and trigger.to_state is not none
                           and trigger.from_state.state not in ['unknown', 'unavailable']
                           and trigger.to_state.state == 'Walking'
                           and is_state('${p.person}', 'home')
                           and is_state('input_boolean.goodnight', 'on') }}
                      '';
                    }
                    {
                      action = "input_text.set_value";
                      target.entity_id = "input_text.${p.id}_sleep_walking_at";
                      data.value = "{{ trigger.to_state.last_changed.isoformat() }}";
                    }
                  ];
                }
              ];
              default = [
                {
                  action = "input_select.select_option";
                  target.entity_id = "input_select.${p.id}_sleep_focus_phase";
                  data.option = ''
                    {% set old = trigger.from_state.state if trigger.from_state else 'unknown' %}
                    {% set new = trigger.to_state.state if trigger.to_state else 'unknown' %}
                    {% if trigger.id in ['presence', 'night'] %}
                      {{ 'unverified' if is_state('input_select.${p.id}_sleep_focus_phase', 'awake')
                         else states('input_select.${p.id}_sleep_focus_phase') }}
                    {% elif old in ['unknown', 'unavailable'] or new in ['unknown', 'unavailable']
                          or (new == "" and trigger.to_state.attributes.get('Is focused') != false) %}
                      unverified
                    {% elif new == 'Sleep' %}
                      asleep
                    {% elif old == 'Sleep' and is_state('input_select.${p.id}_sleep_focus_phase', 'asleep')
                          and is_state('${p.person}', 'home')
                          and is_state('input_boolean.goodnight', 'on') %}
                      awake
                    {% elif is_state('input_select.${p.id}_sleep_focus_phase', 'awake') %}
                      awake
                    {% else %}
                      unverified
                    {% endif %}
                  '';
                }
              ];
            }
          ];
        }) people
        ++ [
          {
            alias = "Sleep Focus - Shared Sleep";
            id = "sleep_focus_shared_routines";
            mode = "restart";
            trigger = [
              {
                platform = "state";
                entity_id = map (p: "input_select.${p.id}_sleep_focus_phase") people;
                to = null;
                id = "focus";
              }
              {
                # A presence change cancels a pending routine, never initiates it.
                platform = "state";
                entity_id = map (p: p.person) people ++ map (p: "sensor.${p.phone}_ssid") people;
                to = null;
                id = "presence";
              }
              {
                platform = "time_pattern";
                minutes = "/1";
                id = "clock";
              }
            ];
            # A tick must not restart the two-minute wait for a new Focus change.
            condition = {
              condition = "or";
              conditions = [
                {
                  condition = "trigger";
                  id = [
                    "focus"
                    "presence"
                  ];
                }
                {
                  # The GPS timer can be off or already running when Wi-Fi
                  # adds someone. In that case debounce the actual occupants.
                  condition = "template";
                  value_template = ''
                    {% set cutoff = now().timestamp() - 120 %}
                    {% set wifi = namespace(home=false, stable=true) %}
                    {% for person, ssid, phase in [
                      ('person.edmund_miller', 'sensor.edmunds_iphone_ssid', 'input_select.edmund_sleep_focus_phase'),
                      ('person.moni', 'sensor.monicas_iphone_ssid', 'input_select.monica_sleep_focus_phase')
                    ] %}
                      {% if not is_state(person, 'home') and is_state(ssid, 'Aviato') %}
                        {% set wifi.home = true %}
                        {% if as_timestamp(states[ssid].last_changed) > cutoff %}{% set wifi.stable = false %}{% endif %}
                      {% endif %}
                      {% if (is_state(person, 'home') or is_state(ssid, 'Aviato')) and
                            (not is_state(phase, 'asleep') or as_timestamp(states[phase].last_changed) > cutoff) %}
                        {% set wifi.stable = false %}
                      {% endif %}
                    {% endfor %}
                    {% set sensor = 'binary_sensor.sleep_focus_everyone_asleep' %}
                    {{ wifi.stable if wifi.home else
                       is_state(sensor, 'on') and as_timestamp(states[sensor].last_changed) <= cutoff }}
                  '';
                }
                bothInBed
              ];
            };
            action = [
              {
                condition = "trigger";
                id = [
                  "focus"
                  "clock"
                ];
              }
              {
                "if" = "{{ trigger.id == 'focus' }}";
                "then" = [ { delay.minutes = 2; } ];
              }
              {
                variables.night = ''
                  {% set start = today_at('12:00') %}
                  {{ (start - timedelta(days=1) if now() < start else start).date().isoformat() }}
                '';
              }
              {
                condition = "time";
                after = "20:00:00";
                before = "04:00:00";
              }
              {
                condition = "template";
                value_template = ''
                  {% set target = states('input_text.bedtime_target') %}
                  {{ target.startswith(night ~ 'T') and as_timestamp(target, none) is not none
                     and as_timestamp(now()) >= as_timestamp(target) + 900
                     and states('input_text.sleep_focus_last_sleep') != night }}
                '';
              }
              {
                condition = "state";
                entity_id = "input_boolean.sleep_done";
                state = "off";
              }
              {
                condition = "or";
                conditions = [
                  bothInBed
                  {
                    condition = "template";
                    value_template = bedtimeReadiness;
                  }
                ];
              }
              {
                action = "input_text.set_value";
                target.entity_id = "input_text.sleep_focus_last_sleep";
                data.value = "{{ night }}";
              }
              {
                action = "script.turn_on";
                target.entity_id = "script.sleep";
              }
            ];
          }
          {
            alias = "Sleep Focus - Shared Morning with Walking";
            id = "sleep_focus_shared_morning";
            mode = "restart";
            trigger = [
              {
                platform = "state";
                entity_id =
                  (map (p: "input_select.${p.id}_sleep_focus_phase") people)
                  ++ (map (p: "input_text.${p.id}_sleep_walking_at") people);
                to = null;
                id = "evidence";
              }
              {
                # Losing readiness cancels the wait, but restoring it alone
                # cannot substitute for a new Focus or movement transition.
                platform = "state";
                entity_id = "binary_sensor.sleep_focus_everyone_awake";
                to = "off";
                id = "cancel";
              }
              {
                platform = "state";
                entity_id = map (p: p.person) people;
                to = null;
                id = "presence";
              }
            ];
            action = [
              {
                condition = "trigger";
                id = "evidence";
              }
              { delay.seconds = 30; }
              {
                # Evaluate timestamps now rather than trust the template
                # sensor's minute-cached freshness at the end of the wait.
                condition = "template";
                value_template = morningReadiness;
              }
              {
                condition = "state";
                entity_id = "input_boolean.goodnight";
                state = "on";
              }
              {
                # Late iOS movement still belongs to the night-mode session
                # that began earlier, not the next night after today's noon.
                variables.night = ''
                  {% set entered = as_local(states.input_boolean.goodnight.last_changed) %}
                  {% set start = entered.replace(hour=12, minute=0, second=0, microsecond=0) %}
                  {{ (start - timedelta(days=1) if entered < start else start).date().isoformat() }}
                '';
              }
              {
                condition = "template";
                value_template = "{{ states('input_text.sleep_focus_last_morning') != night }}";
              }
              {
                action = "input_text.set_value";
                target.entity_id = "input_text.sleep_focus_last_morning";
                data.value = "{{ night }}";
              }
              {
                action = "script.turn_on";
                target.entity_id = "script.good_morning";
              }
            ];
          }
        ]
      )
    );
  };
}
