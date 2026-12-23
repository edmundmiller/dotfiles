{
  config,
  lib,
  pkgs,
  isDarwin,
  ...
}:
let
  admission = pkgs.writeShellScript "ha-family-ops-admission" ''
    export PATH=${lib.makeBinPath [ pkgs.coreutils ]}
    exec ${pkgs.bash}/bin/bash ${./require-family-ops.sh} \
      ${lib.escapeShellArg config.services.home-assistant.configDir} \
      /var/lib/family-ops-home-assistant ${pkgs.jq}/bin/jq
  '';
in
{
  config = lib.optionalAttrs (!isDarwin) (
    lib.mkIf config.modules.services.hass.enable {
      assertions = [
        {
          assertion =
            config.services.home-assistant.config == null
            && config.services.home-assistant.lovelaceConfig == null
            && config.services.home-assistant.lovelaceConfigFile == null
            && lib.all (paths: paths == [ ]) (builtins.attrValues config.services.home-assistant.blueprints);
          message = "Family Ops Alchemy is the sole owner of HA configuration, dashboards and blueprints.";
        }
      ];

      # Provision custody, not config. No first-boot generation or automatic adoption.
      systemd.tmpfiles.rules = [
        "d /var/lib/family-ops-home-assistant 0750 root hass -"
      ];
      # Read root-private Alchemy state without granting hass access to it.
      # Only this immutable, read-only admission command runs as root.
      systemd.services.home-assistant.serviceConfig.ExecStartPre = lib.mkBefore [
        "+${admission}"
      ];
      # This immutable marker also opts the first native-to-Alchemy host switch
      # into guarded recovery. Later deployments do not repeat the cutover.
      environment.etc."home-assistant/family-ops-retirement".source =
        pkgs.writeShellScript "ha-family-ops-retirement" ''
          export PATH=${
            lib.makeBinPath [
              pkgs.coreutils
              pkgs.diffutils
              pkgs.gnugrep
              pkgs.jq
              pkgs.systemd
            ]
          }
          exec ${pkgs.bash}/bin/bash ${./retire-native.sh} "$1" \
            ${lib.escapeShellArg config.services.home-assistant.configDir} \
            /var/lib/family-ops-home-assistant ${admission} \
            /run/current-system /run/systemd/system
        '';
    }
  );
}
