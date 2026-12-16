{ nixosConfig, pkgs }:
let
  hass = nixosConfig.config.services.home-assistant.package;
  haConfig = nixosConfig.config.services.home-assistant.config;
  python = hass.python3Packages.python.withPackages (_: hass.propagatedBuildInputs);
  morningConfig = pkgs.writeText "good-morning-config.json" (
    builtins.toJSON {
      inherit (haConfig) scene input_boolean;
      script = {
        inherit (haConfig.script)
          good_morning
          get_ready_for_bed
          goodnight
          sleep
          ;
      };
    }
  );
  automationConfig =
    id:
    pkgs.writeText "${id}.json" (
      builtins.toJSON (
        builtins.head (builtins.filter (automation: automation.id == id) haConfig.automation)
      )
    );
  puraConfig = pkgs.writeText "pura-arrival-config.json" (
    builtins.toJSON haConfig.script.pura_arrive_home_freshen
  );
  christmasConfig = pkgs.writeText "christmas-config.json" (
    builtins.toJSON {
      automation = builtins.filter (
        automation:
        builtins.elem automation.id [
          "christmas_lights"
          "sundown"
        ]
      ) haConfig.automation;
      script = { inherit (haConfig.script) everything_off sundown; };
    }
  );
  petsConfig = pkgs.writeText "pets-config.json" (
    builtins.toJSON {
      input_datetime = { inherit (haConfig.input_datetime) phoebe_last_fed; };
      input_text = pkgs.lib.filterAttrs (name: _: pkgs.lib.hasPrefix "phoebe_" name) haConfig.input_text;
      input_number = pkgs.lib.filterAttrs (
        name: _: pkgs.lib.hasPrefix "phoebe_" name
      ) haConfig.input_number;
      script = { inherit (haConfig.script) phoebe_record_food; };
      template = [
        {
          sensor = builtins.filter (sensor: pkgs.lib.hasPrefix "phoebe_" (sensor.unique_id or "")) (
            pkgs.lib.concatMap (template: template.sensor or [ ]) haConfig.template
          );
        }
      ];
      automation = builtins.filter (
        automation:
        builtins.elem automation.id [
          "phoebe_kibble_nfc_record_feeding"
          "phoebe_dental_treat_nfc_record_or_warn"
        ]
      ) haConfig.automation;
    }
  );
  monicaConfig = pkgs.writeText "monica-routine-config.json" (
    builtins.toJSON {
      input_datetime = { inherit (haConfig.input_datetime) shared_bedtime; };
      input_text = {
        inherit (haConfig.input_text)
          monica_routine_started_at
          monica_in_bed_at
          edmund_in_bed_at
          bedtime_target
          edmund_bedtime_cue
          monica_bedtime_cue
          ;
      };
      input_boolean = { inherit (haConfig.input_boolean) goodnight; };
      timer = { inherit (haConfig.timer) mirror_bedtime; };
      template = builtins.filter (
        template:
        builtins.any (sensor: (sensor.unique_id or "") == "monica_bedtime_routine_duration") (
          template.sensor or [ ]
        )
      ) haConfig.template;
      automation = builtins.filter (
        automation:
        builtins.elem automation.id [
          "monica_mirror_nfc_get_ready_for_bed"
          "monica_nightstand_nfc_goodnight"
          "edmund_bedtime_check_in"
          "monica_bedtime_check_in"
          "initialize_shared_bedtime"
          "personal_bedtime_reminders"
          "clear_bedtime_live_activity"
        ]
      ) haConfig.automation;
    }
  );
  focusConfig = pkgs.writeText "sleep-focus-config.json" (
    builtins.toJSON {
      inherit (haConfig) input_boolean;
      input_select = pkgs.lib.filterAttrs (
        name: _: pkgs.lib.hasSuffix "_sleep_focus_phase" name
      ) haConfig.input_select;
      input_text = {
        inherit (haConfig.input_text)
          sleep_focus_last_sleep
          sleep_focus_last_morning
          sleep_schedule_key
          bedtime_target
          edmund_bedtime_cue
          monica_bedtime_cue
          edmund_sleep_walking_at
          monica_sleep_walking_at
          ;
      };
      template = builtins.filter (
        template:
        builtins.any (sensor: pkgs.lib.hasPrefix "sleep_focus_everyone_" (sensor.unique_id or "")) (
          template.binary_sensor or [ ]
        )
      ) haConfig.template;
      automation = builtins.filter (
        automation:
        builtins.elem automation.id [
          "edmund_track_sleep_focus"
          "monica_track_sleep_focus"
          "sleep_focus_shared_routines"
          "sleep_focus_shared_morning"
          "personal_bedtime_reminders"
          "circadian_sleep_homeostasis"
          "monica_awake_detection"
        ]
      ) haConfig.automation;
    }
  );
in
pkgs.runCommand "ha-behavior-tests" { nativeBuildInputs = [ python ]; } ''
  export HOME=$TMPDIR
  export PYTHONDONTWRITEBYTECODE=1
  export PYTHONPATH=${hass}/${python.sitePackages}
  python3 ${./test_good_morning.py} ${morningConfig} -v
  python3 ${./test_bedtime_audio.py} ${automationConfig "white_noise_with_bedtime_audiobook"} -v
  python3 ${./test_entrance_night_light.py} ${automationConfig "entrance_night_light_off_when_clear"} -v
  python3 ${./test_pura.py} ${puraConfig} -v
  python3 ${./test_christmas_lights.py} ${christmasConfig} -v
  python3 ${./test_pets.py} ${petsConfig} -v
  python3 ${./test_monica_routine.py} ${monicaConfig} -v
  python3 ${./test_dashboard.py} ${../dashboard.yaml} -v
  python3 ${./test_sleep_focus.py} ${focusConfig} -v
  touch "$out"
''
