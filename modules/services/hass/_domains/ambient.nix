# Ambient domain — sun-based lighting, presence-based automations
# Migrated from Apple Home automations
{ lib, ... }:
let
  inherit (import ../_lib.nix) ensureEnabled;
  # Both automations fire together, before the Christmas plugs can report on.
  christmasSeason = "(now().month == 11 and now().day >= 15) or now().month == 12 or (now().month == 1 and now().day <= 6)";
  sundown = {
    "light.essentials_a19_a60_3" = {
      state = "on";
      brightness = 48; # Left nightstand, 19%
    };
    "light.essentials_a19_a60_4" = {
      state = "on";
      brightness = 48; # Right nightstand, 19%
    };
    "light.living_room_couch_lamp" = {
      state = "on";
      brightness = 191; # 75%
    };
    "light.nanoleaf_multicolor_hd_ls" = {
      state = "on";
      brightness = 204; # Desk, 80%
    };
    "cover.smartwings_window_covering" = "closed";
  };
  christmasLights = [
    "switch.living_room_christmas_tree"
    "switch.white_icicles"
    "switch.christmas_tree_forest"
  ];
in
{
  services.home-assistant.config = {
    homeassistant.customize."switch.plant_glow_light".friendly_name = "Plant Light - Bottom Level";
    homeassistant.customize."switch.living_room_top_plant_light".friendly_name =
      "Plant Light - Top Two Levels";

    scene = lib.mkAfter [
      # West-facing windows — kill lights after sunrise, natural light is enough
      {
        name = "Mid-morning";
        icon = "mdi:weather-sunny";
        entities = {
          "light.kitchen_trashcan" = "off";
          "light.kitchen_dishwasher" = "off";
          "light.essentials_a19_a60_3" = "off"; # Left Night Stand
          "light.essentials_a19_a60_4" = "off"; # Right Nightstand
          "light.essentials_a19_a60_5" = "off"; # Wall Lamp
          "light.living_room_couch_lamp" = "off";
          "light.nanoleaf_multicolor_hd_ls" = "off";
          "light.smart_night_light_w" = "off";
          "cover.smartwings_window_covering" = "closed";
        };
      }
      # Lights on before sunset, blinds closed
      {
        name = "Sundown";
        icon = "mdi:weather-sunset";
        entities = sundown // {
          "light.kitchen_trashcan" = "on";
          "light.kitchen_dishwasher" = "on";
          "light.essentials_a19_a60_5" = "on"; # Wall Lamp
        };
      }
      {
        name = "Christmas Sundown";
        icon = "mdi:pine-tree";
        entities = sundown;
      }
      # Welcome home
      {
        name = "Arrive Home";
        icon = "mdi:home-account";
        entities = {
          "input_boolean.goodnight" = "off";
          "switch.adaptive_lighting_sleep_mode_living_space" = "off";
          "light.kitchen_trashcan" = "on";
          "light.kitchen_dishwasher" = "on";
          "light.essentials_a19_a60_3" = "on"; # Left Night Stand
          "light.essentials_a19_a60_4" = "on"; # Right Nightstand
          "light.essentials_a19_a60_5" = "on"; # Wall Lamp
          "light.living_room_couch_lamp" = "on";
          "light.nanoleaf_multicolor_hd_ls" = "on";
        };
      }
      # Away — most things off, indicators stay on
      {
        name = "Leave Home";
        icon = "mdi:home-export-outline";
        entities = {
          "cover.smartwings_window_covering" = "closed";
          "light.essentials_a19_a60_3" = "off"; # Left Night Stand
          "light.essentials_a19_a60_4" = "off"; # Right Nightstand
          "light.essentials_a19_a60_5" = "off"; # Wall Lamp
          "light.living_room_couch_lamp" = "off";
          "light.nanoleaf_multicolor_hd_ls" = "off";
          "light.smart_night_light_w" = "off";
          "switch.eve_energy_20ebu4101" = "off";
          # Indicators stay on
          "light.kitchen_trashcan" = "on";
          "light.kitchen_dishwasher" = "on";
        };
      }
    ];

    script = lib.mkAfter {
      mid_morning = {
        alias = "Mid-morning";
        icon = "mdi:weather-sunny";
        sequence = [
          {
            action = "scene.turn_on";
            target.entity_id = "scene.mid_morning";
          }
        ];
      };
      sundown = {
        alias = "Sundown";
        icon = "mdi:weather-sunset";
        sequence = [
          {
            action = "scene.turn_on";
            target.entity_id = "{{ 'scene.christmas_sundown' if ${christmasSeason} else 'scene.sundown' }}";
          }
        ];
      };
      arrive_home = {
        alias = "Arrive Home";
        icon = "mdi:home-import-outline";
        sequence = [
          {
            action = "scene.turn_on";
            target.entity_id = "scene.arrive_home";
          }
        ];
      };
      leave_home = {
        alias = "Leave Home";
        icon = "mdi:home-export-outline";
        sequence = [
          {
            action = "scene.turn_on";
            target.entity_id = "scene.leave_home";
          }
        ];
      };
    };

    automation = lib.mkAfter (ensureEnabled [
      {
        alias = "Christmas lights";
        id = "christmas_lights";
        description = "November 15 through January 6: lights before sunset while home, off at bedtime or 11 PM";
        mode = "restart";
        trigger = [
          {
            platform = "sun";
            event = "sunset";
            offset = "-00:30:00";
          }
          {
            platform = "sun";
            event = "sunrise";
          }
          {
            platform = "time";
            at = [
              "23:00:00"
              "00:00:00"
            ];
          }
          {
            platform = "state";
            entity_id = [
              "person.edmund_miller"
              "person.moni"
              "sensor.edmunds_iphone_ssid"
              "sensor.monicas_iphone_ssid"
              "input_boolean.goodnight"
              "input_boolean.vacation_mode"
            ];
            # Ignore attribute-only updates so manual off stays off.
            to = null;
          }
          {
            platform = "state";
            entity_id = christmasLights;
            from = "unavailable";
            not_to = [
              "unknown"
              "unavailable"
            ];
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
                    condition = "template";
                    value_template = "{{ ${christmasSeason} }}";
                  }
                  {
                    condition = "sun";
                    after = "sunset";
                    after_offset = "-00:30:00";
                  }
                  {
                    condition = "time";
                    before = "23:00:00";
                  }
                  {
                    condition = "state";
                    entity_id = "input_boolean.goodnight";
                    state = "off";
                  }
                  {
                    condition = "state";
                    entity_id = "input_boolean.vacation_mode";
                    state = "off";
                  }
                  {
                    condition = "template";
                    value_template = "{{ is_state('person.edmund_miller', 'home') or is_state('person.moni', 'home') or is_state('sensor.edmunds_iphone_ssid', 'Aviato') or is_state('sensor.monicas_iphone_ssid', 'Aviato') }}";
                  }
                ];
                sequence = [
                  {
                    action = "switch.turn_on";
                    target.entity_id = christmasLights;
                  }
                ];
              }
            ];
            default = [
              {
                action = "switch.turn_off";
                target.entity_id = christmasLights;
              }
            ];
          }
        ];
      }

      # --- Sun-based ---
      # Follows Good Morning — once natural light fills the west-facing
      # apartment, artificial lights are unnecessary.
      {
        alias = "Mid-morning";
        id = "mid_morning";
        description = "West-facing windows — kill lights and close blinds after sunrise";
        trigger = {
          platform = "sun";
          event = "sunrise";
          offset = "02:00:00";
        };
        condition = [
          {
            # Only act if we're past the sleep cycle — don't kill lights
            # if someone is still sleeping (goodnight still on)
            condition = "state";
            entity_id = "input_boolean.goodnight";
            state = "off";
          }
        ];
        action = [
          {
            action = "scene.turn_on";
            target.entity_id = "scene.mid_morning";
          }
        ];
      }
      {
        alias = "Sundown";
        id = "sundown";
        description = "Turn on lights and close blinds before sunset";
        trigger = {
          platform = "sun";
          event = "sunset";
          offset = "-00:30:00";
        };
        action = [ { action = "script.sundown"; } ];
      }
      {
        alias = "Dim automated wall lamp";
        id = "dim_automated_wall_lamp";
        description = "Set the Wall Lamp to 25% when an automation or automation-triggered scene turns it on";
        trigger = {
          platform = "state";
          entity_id = "light.essentials_a19_a60_5";
          to = "on";
        };
        condition = {
          condition = "template";
          value_template = "{{ trigger.to_state.context.parent_id is not none }}";
        };
        action = [
          {
            action = "light.turn_on";
            target.entity_id = "light.essentials_a19_a60_5";
            data.brightness = 64;
          }
        ];
      }

      # --- Doors ---
      {
        alias = "Front door opened after dark";
        id = "front_door_night_lights";
        description = "Light the couch lamp when the front door opens after dark and Goodnight is off";
        trigger = {
          platform = "state";
          entity_id = "binary_sensor.eve_door_20ebn9901_door";
          to = "on";
        };
        condition = [
          {
            condition = "state";
            entity_id = "sun.sun";
            state = "below_horizon";
          }
          {
            condition = "state";
            entity_id = "input_boolean.goodnight";
            state = "off";
          }
        ];
        action = [
          {
            action = "light.turn_on";
            target.entity_id = "light.living_room_couch_lamp";
          }
        ];
      }
      {
        alias = "Balcony door opened";
        id = "balcony_opens_couch_lamp";
        description = "Use a dim warm couch light for late-night dog trips, then turn it off after the balcony closes";
        mode = "single";
        trigger = {
          platform = "state";
          entity_id = "binary_sensor.living_room_balcony_door";
          to = "on";
        };
        condition = [
          {
            condition = "state";
            entity_id = "input_boolean.goodnight";
            state = "on";
          }
          {
            condition = "state";
            entity_id = "light.living_room_couch_lamp";
            state = "off";
          }
        ];
        action = [
          {
            action = "light.turn_on";
            target.entity_id = "light.living_room_couch_lamp";
            data = {
              brightness_pct = 10;
              rgb_color = [
                255
                56
                0
              ];
            };
          }
          {
            wait_for_trigger = [
              {
                platform = "state";
                entity_id = "binary_sensor.living_room_balcony_door";
                to = "off";
                "for".minutes = 2;
              }
            ];
            timeout.hours = 1;
            continue_on_timeout = false;
          }
          {
            action = "light.turn_off";
            target.entity_id = "light.living_room_couch_lamp";
          }
          {
            action = "adaptive_lighting.set_manual_control";
            data = {
              entity_id = "switch.adaptive_lighting_living_space";
              lights = [ "light.living_room_couch_lamp" ];
              manual_control = false;
            };
          }
        ];
      }

      # --- Occupancy ---
      {
        alias = "Entrance occupancy";
        id = "entrance_occupancy_night_light";
        description = "Turn on the entrance night light when motion is detected";
        trigger = {
          platform = "state";
          entity_id = "binary_sensor.smart_night_light_w_occupancy";
          to = "on";
        };
        condition = {
          condition = "state";
          entity_id = "light.smart_night_light_w";
          state = "off";
        };
        action = [
          {
            action = "light.turn_on";
            target.entity_id = "light.smart_night_light_w";
          }
          {
            # Apply the current AL mode, including sleep mode during Goodnight.
            action = "adaptive_lighting.apply";
            data = {
              entity_id = "switch.adaptive_lighting_living_space";
              lights = [ "light.smart_night_light_w" ];
              adapt_color = true;
              adapt_brightness = true;
            };
          }
        ];
      }
      {
        alias = "Entrance night light off when clear";
        id = "entrance_night_light_off_when_clear";
        description = "Turn off after two minutes without motion, including after reconnects or HA restarts";
        mode = "restart";
        trigger = [
          {
            platform = "state";
            entity_id = "binary_sensor.smart_night_light_w_occupancy";
            to = "off";
          }
          {
            platform = "state";
            entity_id = "light.smart_night_light_w";
            to = "on";
          }
          {
            platform = "homeassistant";
            event = "start";
          }
        ];
        action = [
          { delay.minutes = 2; }
          {
            condition = "state";
            entity_id = "binary_sensor.smart_night_light_w_occupancy";
            state = "off";
            "for".minutes = 2;
          }
          {
            action = "light.turn_off";
            target.entity_id = "light.smart_night_light_w";
            continue_on_error = true;
          }
          {
            wait_template = "{{ is_state('light.smart_night_light_w', 'off') }}";
            timeout.seconds = 10;
            continue_on_timeout = true;
          }
          {
            condition = "template";
            value_template = "{{ not is_state('light.smart_night_light_w', 'off') }}";
          }
          {
            condition = "state";
            entity_id = "binary_sensor.smart_night_light_w_occupancy";
            state = "off";
            "for".minutes = 2;
          }
          {
            action = "light.turn_off";
            target.entity_id = "light.smart_night_light_w";
          }
        ];
      }

      # --- Plant light schedule ---
      {
        alias = "Plant lights on";
        id = "plant_glow_light_on";
        description = "Bottom-level and top-two-level plant lights on at 8 AM daily";
        trigger = {
          platform = "time";
          at = "08:00:00";
        };
        action = [
          {
            action = "switch.turn_on";
            target.entity_id = [
              "switch.plant_glow_light"
              "switch.living_room_top_plant_light"
            ];
          }
        ];
      }
      {
        alias = "Plant lights off";
        id = "plant_glow_light_off";
        description = "Bottom-level and top-two-level plant lights off at 9 PM daily";
        trigger = {
          platform = "time";
          at = "21:00:00";
        };
        action = [
          {
            action = "switch.turn_off";
            target.entity_id = [
              "switch.plant_glow_light"
              "switch.living_room_top_plant_light"
            ];
          }
        ];
      }

      # --- Presence ---
      {
        alias = "Arrival flash wall lamp";
        id = "arrival_flash_wall_lamp";
        description = "Flash Wall Lamp blue for Edmund, yellow for Monica, then restore previous state";
        mode = "queued";
        max = 4;
        trigger = [
          {
            platform = "state";
            entity_id = "person.edmund_miller";
            to = "home";
          }
          {
            platform = "state";
            entity_id = "person.edmund_miller";
            to = "Parking Lot";
          }
          {
            platform = "state";
            entity_id = "person.moni";
            to = "home";
          }
          {
            platform = "state";
            entity_id = "person.moni";
            to = "Parking Lot";
          }
        ];
        action = [
          {
            variables.arrival_wall_lamp_previous_state = "{{ states('light.essentials_a19_a60_5') }}";
          }
          {
            action = "scene.create";
            data = {
              scene_id = "arrival_wall_lamp_previous";
              snapshot_entities = [ "light.essentials_a19_a60_5" ];
            };
          }
          {
            choose = [
              {
                conditions = [
                  {
                    condition = "template";
                    value_template = "{{ trigger.entity_id == 'person.edmund_miller' }}";
                  }
                ];
                sequence = [
                  {
                    repeat = {
                      count = 3;
                      sequence = [
                        {
                          action = "light.turn_on";
                          target.entity_id = "light.essentials_a19_a60_5";
                          data = {
                            brightness = 255;
                            hs_color = [
                              240
                              100
                            ];
                          };
                        }
                        { delay.milliseconds = 400; }
                        {
                          action = "light.turn_off";
                          target.entity_id = "light.essentials_a19_a60_5";
                        }
                        { delay.milliseconds = 400; }
                      ];
                    };
                  }
                ];
              }
            ];
            default = [
              {
                repeat = {
                  count = 3;
                  sequence = [
                    {
                      action = "light.turn_on";
                      target.entity_id = "light.essentials_a19_a60_5";
                      data = {
                        brightness = 255;
                        hs_color = [
                          60
                          100
                        ];
                      };
                    }
                    { delay.milliseconds = 400; }
                    {
                      action = "light.turn_off";
                      target.entity_id = "light.essentials_a19_a60_5";
                    }
                    { delay.milliseconds = 400; }
                  ];
                };
              }
            ];
          }
          {
            action = "scene.turn_on";
            target.entity_id = "scene.arrival_wall_lamp_previous";
          }
          {
            choose = [
              {
                conditions = [
                  {
                    condition = "template";
                    value_template = "{{ arrival_wall_lamp_previous_state == 'off' }}";
                  }
                ];
                sequence = [
                  { delay.seconds = 2; }
                  {
                    action = "light.turn_off";
                    target.entity_id = "light.essentials_a19_a60_5";
                  }
                ];
              }
            ];
          }
          {
            action = "adaptive_lighting.set_manual_control";
            data = {
              entity_id = "switch.adaptive_lighting_living_space";
              lights = [ "light.essentials_a19_a60_5" ];
              manual_control = false;
            };
          }
          {
            action = "adaptive_lighting.apply";
            data = {
              entity_id = "switch.adaptive_lighting_living_space";
              lights = [ "light.essentials_a19_a60_5" ];
              adapt_color = true;
              adapt_brightness = true;
              turn_on_lights = false;
            };
          }
        ];
      }
      {
        alias = "First person arrives home";
        id = "first_person_arrives";
        description = "Welcome home — lights on, house mode Home";
        trigger = [
          {
            platform = "state";
            entity_id = "person.edmund_miller";
            to = "home";
          }
          {
            platform = "state";
            entity_id = "person.moni";
            to = "home";
          }
        ];
        condition = [
          {
            # First to arrive — the triggering person is already "home",
            # so exactly 1 person home means nobody was here before
            condition = "template";
            value_template = "{{ states.person | selectattr('state', 'eq', 'home') | list | length == 1 }}";
          }
          {
            # Only run the welcome-light scene at night
            condition = "state";
            entity_id = "sun.sun";
            state = "below_horizon";
          }
        ];
        action = [
          {
            action = "scene.turn_on";
            target.entity_id = "scene.arrive_home";
          }
        ];
      }
      {
        alias = "Last person leaves home";
        id = "last_person_leaves";
        description = "Everything off (except indicators), close blinds, away mode";
        trigger = [
          {
            platform = "state";
            entity_id = "person.edmund_miller";
            from = "home";
          }
          {
            platform = "state";
            entity_id = "person.moni";
            from = "home";
          }
        ];
        condition = [
          {
            # Only fire when no one is home
            condition = "template";
            value_template = "{{ states.person | selectattr('state', 'eq', 'home') | list | length == 0 }}";
          }
          {
            # Don't override vacation mode — it manages its own state
            condition = "state";
            entity_id = "input_boolean.vacation_mode";
            state = "off";
          }
        ];
        action = [
          {
            action = "scene.turn_on";
            target.entity_id = "scene.leave_home";
          }
          {
            action = "script.tv_off_if_on";
          }
        ];
      }

    ]);
  };
}
