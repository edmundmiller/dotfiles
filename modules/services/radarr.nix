{
  config,
  lib,
  isDarwin,
  ...
}:
with lib;
with lib.my;
let
  cfg = config.modules.services.radarr;
in
{
  options.modules.services.radarr = {
    enable = mkBoolOpt false;
    tailscaleService = {
      enable = mkBoolOpt false;
      serviceName = mkOpt types.str "radarr";
    };
  }
  // lib.my.mkRegistry {
    gatus = {
      name = "Radarr";
      order = 60;
      group = "Media";
      url = "http://localhost:7878/ping";
      conditions = [ "[STATUS] == 200" ];
      alerts = true;
    };
    homepage = {
      group = "Downloads";
      name = "Radarr";
      order = 10;
      href =
        if cfg.tailscaleService.enable then
          "https://${cfg.tailscaleService.serviceName}.cinnamon-rooster.ts.net"
        else
          "http://nuc.cinnamon-rooster.ts.net:7878";
      description = "Movies";
      icon = "radarr.svg";
    };
  };

  config = mkIf cfg.enable (
    optionalAttrs (!isDarwin) {
      services.radarr.enable = true;
      services.radarr.openFirewall = !cfg.tailscaleService.enable;

      services.tailscale.serve = mkIf cfg.tailscaleService.enable {
        enable = true;
        services.${cfg.tailscaleService.serviceName}.endpoints."tcp:443" = "http://127.0.0.1:7878";
      };
    }
  );
}
