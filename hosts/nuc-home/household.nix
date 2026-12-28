{
  config,
  lib,
  pkgs,
  productionConfig,
  ...
}:
let
  ha = productionConfig.services.home-assistant;
  homeLive = "/var/lib/nuc-cutover/home-live";
in
{
  imports = [
    ../nuc/jellyfin.nix
    # Keep the Family Ops admission check without importing the full NUC service stack.
    (import ../../modules/services/hass/_family-ops.nix {
      inherit lib pkgs;
      isDarwin = false;
      config = {
        inherit (config) services;
        modules.services.hass.enable = true;
      };
    })
  ];

  services.home-assistant = {
    enable = true;
    inherit (ha)
      package
      extraComponents
      extraPackages
      customComponents
      customLovelaceModules
      configDir
      config
      lovelaceConfig
      lovelaceConfigFile
      blueprints
      openFirewall
      ;
  };
  services.jellyfin.enable = true;

  networking.firewall.allowedTCPPorts = [
    8123
    21063
  ];
  networking.firewall.interfaces.tailscale0.allowedTCPPorts = [ 8096 ];

  # Nabu Casa ZBT-2 (Zigbee + Thread)
  services.udev.extraRules = ''
    SUBSYSTEM=="tty", ATTRS{idVendor}=="303a", ATTRS{idProduct}=="831a", GROUP="dialout", MODE="0660", SYMLINK+="zbt2"
  '';
  users.users.hass.extraGroups = [ "dialout" ];

  # Only the operator creates home-live, after the final copy and source fencing.
  systemd.tmpfiles.rules = [ "d /var/lib/nuc-cutover 0700 root root -" ];
  systemd.tmpfiles.settings."10-hass-nix-yaml"."${ha.configDir}/secrets.yaml"."L+".argument =
    config.age.secrets.hass-secrets.path;

  systemd.services = {
    home-assistant = {
      requires = [ "postgresql.service" ];
      after = [ "postgresql.service" ];
      unitConfig = {
        ConditionPathExists = homeLive;
        ConditionFileNotEmpty = [
          "${ha.configDir}/.storage/auth"
          "${ha.configDir}/.storage/core.config_entries"
          "${ha.configDir}/secrets.yaml"
        ];
      };
    };

    # Preserve the migration's !live condition: never overwrite a restored 12 tree.
    jellyfin-prepare-12.unitConfig.ConditionPathExists = lib.mkForce [
      homeLive
      productionConfig.systemd.services.jellyfin-prepare-12.unitConfig.ConditionPathExists
    ];
    jellyfin.unitConfig = {
      ConditionPathExists = homeLive;
      ConditionFileNotEmpty = [
        "/var/lib/jellyfin-12/live/config/system.xml"
        "/var/lib/jellyfin-12/live/data/jellyfin.db"
      ];
    };
    # Wants dependencies can run even when systemd skips Jellyfin itself.
    jellyfin-playback-check.unitConfig.ConditionPathExists = homeLive;
    jellyfin-network-check.unitConfig.ConditionPathExists = homeLive;
  };
}
