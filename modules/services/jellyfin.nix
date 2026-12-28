# Jellyfin - self-hosted media server
# Tailscale: https://jellyfin.<tailnet>.ts.net
# Direct: http://<tailscale-ip>:8096
#
# Setup (one-time):
# 1. Tailscale admin → Services → Create service
# 2. Name: "jellyfin", endpoint: tcp:443, tag: tag:server
# 3. Deploy: hey nuc
# 4. Approve host in admin console
{
  config,
  lib,
  isDarwin,
  ...
}:
with lib;
with lib.my;
let
  cfg = config.modules.services.jellyfin;
in
{
  options.modules.services.jellyfin = {
    enable = mkBoolOpt false;

    tailscaleService = {
      enable = mkBoolOpt false;
      serviceName = mkOpt types.str "jellyfin";
    };
  }
  // lib.my.mkRegistry {
    gatus = {
      name = "Jellyfin";
      order = 40;
      group = "Media";
      url = "https://jellyfin.cinnamon-rooster.ts.net/health";
      conditions = [ "[STATUS] == 200" ];
      alerts = true;
    };
    homepage = {
      group = "Media";
      name = "Jellyfin";
      order = 10;
      # Use svc URL so 1Password login matching works on the same host.
      href = "https://jellyfin.cinnamon-rooster.ts.net";
      description = "Media server";
      icon = "jellyfin.svg";
    };
  };

  # NixOS-only service
  config = mkIf cfg.enable (
    optionalAttrs (!isDarwin) {
      # Hosts grant LAN access separately. Don't open DLNA or discovery globally.
      services.jellyfin.enable = true;

      user.extraGroups = [ "jellyfin" ];
      networking.firewall.interfaces.tailscale0.allowedTCPPorts = [ 8096 ];

      services.tailscale.serve = mkIf cfg.tailscaleService.enable {
        enable = true;
        services.${cfg.tailscaleService.serviceName}.endpoints."tcp:443" = "http://localhost:8096";
      };
    }
  );
}
