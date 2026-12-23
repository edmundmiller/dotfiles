{ nixosConfig, pkgs }:
let
  cfg = nixosConfig.config;
  ha = cfg.services.home-assistant;
  services = cfg.systemd.services;
  files = cfg.systemd.tmpfiles.settings."10-hass-nix-yaml";
  assertions = [
    {
      test =
        ha.enable
        && ha.config == null
        && ha.lovelaceConfig == null
        && ha.lovelaceConfigFile == null
        && pkgs.lib.all (paths: paths == [ ]) (builtins.attrValues ha.blueprints);
      msg = "Native HA must stay enabled without a competing Nix YAML writer.";
    }
    {
      test = pkgs.lib.all (name: !(builtins.hasAttr name services)) [
        "hass-reload-config"
        "hass-sweep-unmanaged"
        "hass-apply-devices"
      ];
      msg = "Dotfiles must not reload config, delete orphans, or assign device areas.";
    }
    {
      test =
        builtins.attrNames files == [ "${ha.configDir}/secrets.yaml" ]
        && files."${ha.configDir}/secrets.yaml"."L+".argument == cfg.age.secrets.hass-secrets.path;
      msg = "Only secret YAML may remain host-owned.";
    }
    {
      test = builtins.any (
        command: pkgs.lib.hasPrefix "+" command && pkgs.lib.hasInfix "ha-family-ops-admission" command
      ) services.home-assistant.serviceConfig.ExecStartPre;
      msg = "Native HA startup must refuse a missing external ownership handoff.";
    }
    {
      test = builtins.elem "/var/lib/family-ops-home-assistant" cfg.services.restic.backups.daily.paths;
      msg = "Backups must retain Alchemy state and the immutable config releases.";
    }
    {
      test = builtins.all (name: builtins.elem name ha.extraComponents) [
        "smart_meter_texas"
        "co2signal"
        "mcp"
        "rest_command"
        "default_config"
        "event"
        "homeassistant"
        "homekit"
        "lovelace"
        "recorder"
        "template"
        "intent_script"
        "shell_command"
        "sun"
        "time"
        "webhook"
      ];
      msg = "Removing declarative YAML must not remove its integration dependencies.";
    }
    {
      test =
        builtins.elem 8123 cfg.networking.firewall.allowedTCPPorts
        && cfg.services.tailscale.serve.enable
        &&
          cfg.services.tailscale.serve.services.homeassistant.endpoints."tcp:443" == "http://localhost:8123"
        &&
          cfg.services.tailscale.serve.services.homebridge.endpoints."tcp:443"
          == "http://localhost:${toString cfg.modules.services.hass.homebridge.tailscaleService.port}";
      msg = "HA firewall and Tailscale must preserve port 8123.";
    }
  ];
  failures = builtins.filter (a: !a.test) assertions;
in
pkgs.runCommand "ha-runtime-ownership"
  {
    passthru = { inherit assertions failures; };
  }
  ''
    ${pkgs.lib.optionalString (failures != [ ]) ''
      echo ${pkgs.lib.escapeShellArg (builtins.toJSON failures)} >&2
      exit 1
    ''}
    mkdir -p "$out"
    echo "All ${toString (builtins.length assertions)} HA runtime ownership assertions passed." > "$out/result"
  ''
