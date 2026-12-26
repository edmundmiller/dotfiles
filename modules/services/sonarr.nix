{
  config,
  lib,
  isDarwin,
  ...
}:
with lib;
with lib.my;
let
  cfg = config.modules.services.sonarr;
in
{
  options.modules.services.sonarr = {
    enable = mkBoolOpt false;
    tailscaleService = {
      enable = mkBoolOpt false;
      serviceName = mkOpt types.str "sonarr";
    };
  }
  // lib.my.mkRegistry {
    gatus = {
      name = "Sonarr";
      order = 50;
      group = "Media";
      url = "http://localhost:8989/ping";
      conditions = [ "[STATUS] == 200" ];
      alerts = true;
    };
    homepage = {
      group = "Downloads";
      name = "Sonarr";
      order = 20;
      href =
        if cfg.tailscaleService.enable then
          "https://${cfg.tailscaleService.serviceName}.cinnamon-rooster.ts.net"
        else
          "http://nuc.cinnamon-rooster.ts.net:8989";
      description = "TV shows";
      icon = "sonarr.svg";
    };
  };

  config = mkIf cfg.enable (
    optionalAttrs (!isDarwin) {
      services.sonarr.enable = true;
      services.sonarr.openFirewall = !cfg.tailscaleService.enable;

      services.tailscale.serve = mkIf cfg.tailscaleService.enable {
        enable = true;
        services.${cfg.tailscaleService.serviceName}.endpoints."tcp:443" = "http://127.0.0.1:8989";
      };
    }
  );
}
