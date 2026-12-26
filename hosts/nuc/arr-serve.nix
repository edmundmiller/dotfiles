{
  config,
  lib,
  pkgs,
  ...
}:
let
  apps = [
    "sonarr"
    "radarr"
    "prowlarr"
  ];
in
{
  # These advertised VIPs don't have MagicDNS records yet. Serve on the
  # node too, without putting any routes on its public port 443 Funnel.
  services = lib.genAttrs apps (_: {
    settings.server.bindaddress = "127.0.0.1";
    settings.auth.method = "External";
  });

  networking.firewall.interfaces.ve-qb.allowedTCPPorts = [ 9696 ];
  systemd.services =
    lib.listToAttrs (
      map (
        app:
        let
          port = toString config.services.${app}.settings.server.port;
        in
        lib.nameValuePair "${app}-https" {
          wantedBy = [ "multi-user.target" ];
          after = [ "tailscaled.service" ];
          wants = [ "tailscaled.service" ];
          serviceConfig = {
            ExecStart = "${lib.getExe config.services.tailscale.package} serve --https=${port} http://127.0.0.1:${port}";
            Restart = "always";
            RestartSec = "5s";
          };
        }
      ) apps
    )
    // {

      # Torrential uses numeric Torznab endpoints over the private veth. Never
      # proxy the UI or the management API to the downloader.
      qb-prowlarr-api = {
        wantedBy = [ "multi-user.target" ];
        after = [
          "container@qb.service"
          "prowlarr.service"
        ];
        serviceConfig = {
          DynamicUser = true;
          Restart = "on-failure";
          RestartSec = "5s";
          ExecStart = "${lib.getExe pkgs.caddy} run --adapter caddyfile --config ${pkgs.writeText "qb-prowlarr.Caddyfile" ''
            {
              admin off
              persist_config off
            }
            :9696 {
              bind 192.168.150.1
              @torznab {
                remote_ip 192.168.150.2
                method GET
                path_regexp ^/[0-9]+/(api|download)/?$
              }
              handle @torznab {
                reverse_proxy 127.0.0.1:9696
              }
              handle {
                respond 403
              }
            }
          ''}";
        };
      };
    };
}
