# Named iPhone Focus transitions, independent of inferred bed/wake activity.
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
  readiness = phase: ''
    {% set ns = namespace(home=0, ready=true) %}
    {% set night = today_at('12:00') %}
    {% if now() < night %}{% set night = night - timedelta(days=1) %}{% endif %}
    {% for person, phone, helper in [
      ('person.edmund_miller', 'edmunds_iphone', 'input_select.edmund_sleep_focus_phase'),
      ('person.moni', 'monicas_iphone', 'input_select.monica_sleep_focus_phase')
    ] %}
      {% set presence = states(person) %}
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
              or not tracked or tracked.state != '${phase}'
              or as_timestamp(tracked.last_changed) < as_timestamp(night)
              or (focus.state == 'Sleep') != ${if phase == "asleep" then "true" else "false"} %}
          {% set ns.ready = false %}
        {% endif %}
      {% endif %}
    {% endfor %}
    {{ ns.home > 0 and ns.ready }}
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
    input_text = {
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
              state = readiness phase;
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
          alias = "${p.name} - Track Named Sleep Focus";
          id = "${p.id}_track_sleep_focus";
          mode = "queued";
          trigger = {
            platform = "state";
            entity_id = "sensor.${p.phone}_focus_name";
            # Null 'to' ignores attribute-only updates.
            to = null;
          };
          action = [
            {
              action = "input_select.select_option";
              target.entity_id = "input_select.${p.id}_sleep_focus_phase";
              data.option = ''
                {% set old = trigger.from_state.state if trigger.from_state else 'unknown' %}
                {% set new = trigger.to_state.state if trigger.to_state else 'unknown' %}
                {% if old in ['unknown', 'unavailable'] or new in ['unknown', 'unavailable'] %}
                  unverified
                {% elif new == 'Sleep' %}
                  asleep
                {% elif old == 'Sleep' and is_state('input_select.${p.id}_sleep_focus_phase', 'asleep')
                      and today_at('06:00') <= now() < today_at('12:00') %}
                  awake
                {% elif is_state('input_select.${p.id}_sleep_focus_phase', 'awake') %}
                  awake
                {% else %}
                  unverified
                {% endif %}
              '';
            }
          ];
        }) people
        ++ [
          {
            alias = "Sleep Focus - Shared Morning and Sleep";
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
                entity_id = map (p: p.person) people;
                to = null;
                id = "presence";
              }
            ];
            action = [
              {
                condition = "trigger";
                id = "focus";
              }
              { delay.minutes = 2; }
              {
                variables.night = ''
                  {% set start = today_at('12:00') %}
                  {{ (start - timedelta(days=1) if now() < start else start).date().isoformat() }}
                '';
              }
              {
                choose = [
                  {
                    conditions = [
                      {
                        condition = "time";
                        after = "20:00:00";
                        before = "04:00:00";
                      }
                      {
                        condition = "state";
                        entity_id = "binary_sensor.sleep_focus_everyone_asleep";
                        state = "on";
                      }
                      {
                        condition = "state";
                        entity_id = "input_boolean.sleep_done";
                        state = "off";
                      }
                      {
                        condition = "template";
                        value_template = "{{ states('input_text.sleep_focus_last_sleep') != night }}";
                      }
                    ];
                    sequence = [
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
                    conditions = [
                      {
                        condition = "time";
                        after = "06:00:00";
                        before = "12:00:00";
                      }
                      {
                        condition = "state";
                        entity_id = "binary_sensor.sleep_focus_everyone_awake";
                        state = "on";
                      }
                      {
                        condition = "state";
                        entity_id = "input_boolean.goodnight";
                        state = "on";
                      }
                      {
                        condition = "template";
                        value_template = "{{ states('input_text.sleep_focus_last_morning') != night }}";
                      }
                    ];
                    sequence = [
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
                ];
              }
            ];
          }
        ]
      )
    );
  };
}
