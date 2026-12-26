{ config, pkgs, ... }:
let
  # Prowlarr has no native HA integration. Gatus discovers all four Media checks.
  integrations = {
    gatus = "http://127.0.0.1:${toString config.modules.services.gatus.port}";
    sonarr = "http://127.0.0.1:${toString config.services.sonarr.settings.server.port}/";
    radarr = "http://127.0.0.1:${toString config.services.radarr.settings.server.port}/";
    qbittorrent = config.modules.services.qb.registry.homepage.href;
  };
  manifest = pkgs.writeText "ha-media-integrations.json" (builtins.toJSON integrations);
in
{
  modules.services.hass.extraComponents = builtins.attrNames integrations;

  # The server's PBKDF2 verifier cannot authenticate an API client.
  age.secrets.qb-ha-client = {
    file = ./secrets/qb/ha-client.age;
    owner = "root";
    mode = "0400";
  };

  systemd.services.hass-media-integrations = {
    description = "Create missing Home Assistant media integrations";
    wantedBy = [ "multi-user.target" ];
    after = [
      "home-assistant.service"
      "gatus.service"
      "sonarr.service"
      "radarr.service"
      "container@qb.service"
    ];
    startLimitIntervalSec = 600;
    startLimitBurst = 12;
    serviceConfig = {
      Type = "oneshot";
      DynamicUser = true;
      LoadCredential = [
        "token:${config.age.secrets.ha-service-token.path}"
        "sonarr:${config.services.sonarr.dataDir}/config.xml"
        "radarr:${config.services.radarr.dataDir}/config.xml"
        "qbittorrent:${config.age.secrets.qb-ha-client.path}"
      ];
      ExecStart = "${pkgs.python3.interpreter} ${./media-integrations.py} ${manifest}";
      Restart = "on-failure";
      RestartSec = "30s";
      TimeoutStartSec = "180s";
      IPAddressDeny = "any";
      IPAddressAllow = "localhost";
    };
  };
}
