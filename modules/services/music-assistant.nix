{
  config,
  lib,
  isDarwin,
  ...
}:
with lib;
with lib.my;
let
  cfg = config.modules.services.music-assistant;
in
{
  options.modules.services.music-assistant = {
    enable = mkBoolOpt false;
    port = mkOption {
      type = types.port;
      default = 8095;
      readOnly = true;
      description = "Music Assistant's fixed server port.";
    };

    tailscaleService = {
      enable = mkBoolOpt false;
      serviceName = mkOpt types.str "music-assistant";
    };
  }
  // lib.my.mkRegistry {
    gatus = {
      name = "Music Assistant";
      order = 190;
      group = "Media";
      alerts = true;
      url = "http://localhost:${toString cfg.port}";
      interval = "60s";
      conditions = [ "[STATUS] == 200" ];
    };
    homepage = {
      group = "Media";
      name = "Music Assistant";
      order = 30;
      href = "https://music-assistant.cinnamon-rooster.ts.net";
      description = "Whole-home audio";
      icon = "music-assistant.svg";
    };
  };

  config = mkIf cfg.enable (
    optionalAttrs (!isDarwin) {
      systemd.tmpfiles.rules = [
        "d /var/lib/music-assistant 0750 root root -"
      ];

      virtualisation.oci-containers.containers.music-assistant = {
        autoStart = true;
        image = "ghcr.io/music-assistant/server:2.10.0.dev2026072904";
        volumes = [ "/var/lib/music-assistant:/data" ];
        extraOptions = [ "--network=host" ];
      };

      networking.firewall.interfaces.tailscale0.allowedTCPPorts = [ cfg.port ];

      services.tailscale.serve = mkIf cfg.tailscaleService.enable {
        enable = true;
        services.${cfg.tailscaleService.serviceName}.endpoints."tcp:443" =
          "http://localhost:${toString cfg.port}";
      };

    }
  );
}
