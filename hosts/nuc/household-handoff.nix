{ config, lib, ... }:
let
  apps = import ./_lib/household-apps.nix;
  marker = name: "/var/lib/nuc-cutover/${name}-moved";
in
{
  # Keep existing dashboards, local clients and the audiobook Funnel on the single live copy.
  systemd.sockets = lib.mapAttrs' (
    name: app:
    lib.nameValuePair "${name}-loopback" {
      wantedBy = [ "sockets.target" ];
      unitConfig.ConditionPathExists = marker name;
      listenStreams = [ "${if name == "homebox" then "127.0.0.1" else "0.0.0.0"}:${toString app.port}" ];
    }
  ) apps;
  systemd.services = lib.mkMerge (
    lib.mapAttrsToList (name: app: {
      ${name}.unitConfig.ConditionPathExists = "!${marker name}";
      "${name}-loopback".serviceConfig = {
        DynamicUser = true;
        ExecStart = "${config.systemd.package}/lib/systemd/systemd-socket-proxyd 100.91.49.46:${toString (app.port + 10000)}";
      };
    }) apps
    ++ [
      {
        restic-backups-audiobookshelf-state.unitConfig.ConditionPathExists = "!${marker "audiobookshelf"}";
        restic-backups-homebox-state.unitConfig.ConditionPathExists = "!${marker "homebox"}";
      }
    ]
  );
}
