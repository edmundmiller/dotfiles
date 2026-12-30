{
  config,
  lib,
  pkgs,
  productionConfig,
  productionPackages,
  ...
}:
let
  ha = productionConfig.services.home-assistant;
  homeLive = "/var/lib/nuc-cutover/home-live";
  mediaLive = "/var/lib/nuc-cutover/jellyfin-live";
  controllerProxy = service: name: port: marker: {
    wantedBy = [ service ];
    after = [
      service
      "tailscaled.service"
    ];
    wants = [ "tailscaled.service" ];
    unitConfig.ConditionPathExists = marker;
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
      Restart = "on-failure";
      RestartSec = "5s";
      ExecStart = "${pkgs.tailscale}/bin/tailscale serve --bg --service=svc:${name} --https=443 http://localhost:${toString port}";
    };
  };
in
{
  imports = [
    ../nuc/jellyfin.nix
    # Reuse the production sampler, expected warnings and climate diagnostics.
    {
      inherit
        (
          (import ../../modules/services/hass/_observability.nix {
            inherit lib pkgs;
            config = lib.recursiveUpdate productionConfig {
              modules.services.hass.healthcheck.expectedOffline =
                productionConfig.modules.services.hass.healthcheck.expectedOffline
                ++ [
                  "roomba/01KHVC3VDQYM01FCTSQH936Z1D" # Squirty
                  "xiaomi_miio/01KK0K973E1P66MBBV5D31594Z" # Air purifier #2
                ];
            };
            isDarwin = false;
          })
        )
        config
        ;
    }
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

  age.secrets.ha-service-token.file = ./secrets/ha-service-token.age;
  systemd.timers.hass-health.unitConfig.ConditionPathExists = lib.mkAfter [ homeLive ];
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

  hardware.firmware = [ pkgs.linux-firmware ];
  hardware.bluetooth.enable = true;
  boot.kernel.sysctl = {
    # Thread border routers advertise the mesh prefix as a /64 on the wired LAN.
    "net.ipv6.conf.eno1.accept_ra_rt_info_max_plen" = 64;
    # Matter reports can be 60s apart on new flows and 600s on established ones.
    "net.netfilter.nf_conntrack_udp_timeout" = 90;
    "net.netfilter.nf_conntrack_udp_timeout_stream" = 660;
  };
  services.matter-server = {
    enable = true;
    inherit (productionConfig.services.matter-server) package extraArgs;
  };
  services.homebridge = {
    enable = true;
    inherit (productionConfig.modules.services.hass.homebridge) settings uiSettings openFirewall;
  };

  networking.firewall.allowedTCPPorts = [
    8123
    21063
  ];
  networking.firewall.interfaces.tailscale0.allowedTCPPorts = [ 8096 ];
  networking.firewall.interfaces.eno1.allowedTCPPorts = [ 8096 ];

  # Nabu Casa ZBT-2 (Zigbee + Thread)
  services.udev.extraRules = ''
    SUBSYSTEM=="tty", ATTRS{idVendor}=="303a", ATTRS{idProduct}=="831a", GROUP="dialout", MODE="0660", SYMLINK+="zbt2"
  '';
  users.users.hass.extraGroups = [ "dialout" ];

  # Each marker follows its own final copy and source fencing.
  systemd.tmpfiles.rules = [ "d /var/lib/nuc-cutover 0700 root root -" ];
  systemd.tmpfiles.settings."10-hass-nix-yaml"."${ha.configDir}/secrets.yaml"."L+".argument =
    config.age.secrets.hass-secrets.path;

  systemd.services = {
    matter-server = {
      path = [ productionPackages.my.chip-ota-provider-app ];
      unitConfig = {
        ConditionPathExists = "/var/lib/nuc-cutover/matter-live";
        ConditionFileNotEmpty = "/var/lib/private/matter-server/chip.json";
      };
    };
    homebridge.unitConfig = {
      ConditionPathExists = "/var/lib/nuc-cutover/homebridge-live";
      ConditionFileNotEmpty = "/var/lib/homebridge/config.json";
      ConditionDirectoryNotEmpty = "/var/lib/homebridge/persist";
    };
    tailscale-homeassistant = controllerProxy "home-assistant.service" "homeassistant" 8123 homeLive;
    tailscale-homeassistant-runtime = {
      wantedBy = [ "hass-health-http.service" ];
      after = [
        "tailscale-homeassistant.service"
        "hass-health-http.service"
      ];
      wants = [ "tailscale-homeassistant.service" ];
      unitConfig.ConditionPathExists = homeLive;
      serviceConfig = {
        Type = "oneshot";
        RemainAfterExit = true;
        Restart = "on-failure";
        RestartSec = "5s";
        ExecStart = "${pkgs.tailscale}/bin/tailscale serve --bg --service=svc:homeassistant --https=443 --set-path=/runtime http://127.0.0.1:8124";
      };
    };
    tailscale-homebridge =
      controllerProxy "homebridge.service" "homebridge" 8581
        "/var/lib/nuc-cutover/homebridge-live";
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
      mediaLive
      productionConfig.systemd.services.jellyfin-prepare-12.unitConfig.ConditionPathExists
    ];
    jellyfin.unitConfig = {
      ConditionPathExists = mediaLive;
      ConditionFileNotEmpty = [
        "/var/lib/jellyfin-12/live/config/system.xml"
        "/var/lib/jellyfin-12/live/data/jellyfin.db"
      ];
    };
    # Wants dependencies can run even when systemd skips Jellyfin itself.
    jellyfin-playback-check.unitConfig.ConditionPathExists = mediaLive;
    jellyfin-network-check.unitConfig.ConditionPathExists = mediaLive;
    jellyfin-network-check.after = [ "tailscale-jellyfin.service" ];
    tailscale-jellyfin = {
      wantedBy = [ "jellyfin.service" ];
      partOf = [ "jellyfin.service" ];
      after = [
        "jellyfin.service"
        "tailscaled.service"
      ];
      wants = [ "tailscaled.service" ];
      unitConfig.ConditionPathExists = mediaLive;
      serviceConfig = {
        Type = "oneshot";
        RemainAfterExit = true;
        Restart = "on-failure";
        RestartSec = "5s";
        ExecStop = "${pkgs.tailscale}/bin/tailscale serve clear svc:jellyfin";
      };
      script = ''
        ${pkgs.curl}/bin/curl -fsS --retry 20 --retry-connrefused --retry-delay 2 --max-time 5 http://127.0.0.1:8096/health | grep -qx Healthy
        exec ${pkgs.tailscale}/bin/tailscale serve --bg --service=svc:jellyfin --https=443 http://localhost:8096
      '';
    };
  };
}
