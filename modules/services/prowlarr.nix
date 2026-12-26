{
  config,
  lib,
  isDarwin,
  ...
}:
with lib;
with lib.my;
let
  cfg = config.modules.services.prowlarr;
in
{
  options.modules.services.prowlarr = {
    enable = mkBoolOpt false;
    tailscaleService = {
      enable = mkBoolOpt false;
      serviceName = mkOpt types.str "prowlarr";
    };
  }
  // lib.my.mkRegistry {
    gatus = {
      name = "Prowlarr";
      order = 70;
      group = "Media";
      url = "http://localhost:9696/ping";
      conditions = [ "[STATUS] == 200" ];
      alerts = true;
    };
    homepage = {
      group = "Downloads";
      name = "Prowlarr";
      order = 30;
      href =
        if cfg.tailscaleService.enable then
          "https://${cfg.tailscaleService.serviceName}.cinnamon-rooster.ts.net"
        else
          "http://nuc.cinnamon-rooster.ts.net:9696";
      description = "Indexer manager";
      icon = "prowlarr.svg";
    };
  };

  config = mkIf cfg.enable (
    optionalAttrs (!isDarwin) {
      services.prowlarr.enable = true;
      services.prowlarr.openFirewall = !cfg.tailscaleService.enable;

      services.tailscale.serve = mkIf cfg.tailscaleService.enable {
        enable = true;
        services.${cfg.tailscaleService.serviceName}.endpoints."tcp:443" = "http://127.0.0.1:9696";
      };
    }
  );
}
