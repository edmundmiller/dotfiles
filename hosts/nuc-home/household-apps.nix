{
  config,
  lib,
  pkgs,
  productionConfig,
  ...
}:
let
  apps = import ../nuc/_lib/household-apps.nix;
  lan = builtins.fromJSON (builtins.readFile ../home-network.json);
  live = name: "/var/lib/nuc-cutover/${name}-live";
  backup = name: {
    inherit (productionConfig.services.restic.backups.${name})
      paths
      exclude
      timerConfig
      extraBackupArgs
      backupPrepareCommand
      backupCleanupCommand
      ;
    environmentFile = config.age.secrets.nuc-r2-env.path;
    pruneOpts = [ ];
  };
in
{
  imports = [ ../nuc/audiobookshelf.nix ];
  users.users.emiller.extraGroups = [ "audiobookshelf" ];
  age.secrets = {
    homebox-env = {
      file = ./secrets/homebox-env.age;
      owner = "homebox";
      group = "homebox";
    };
    lubelogger-env = {
      file = ./secrets/lubelogger-env.age;
      owner = "lubelogger";
    };
    nuc-r2-env.file = ./secrets/nuc-r2-env.age;
  };
  services.audiobookshelf = {
    enable = true;
    host = "127.0.0.1";
    port = apps.audiobookshelf.port;
    inherit (productionConfig.services.audiobookshelf) package;
  };
  services.homebox = {
    enable = true;
    inherit (productionConfig.services.homebox) package settings;
  };
  services.lubelogger = {
    enable = true;
    inherit (productionConfig.services.lubelogger) package port;
    environmentFile = config.age.secrets.lubelogger-env.path;
  };
  services.restic.backups = {
    audiobookshelf-state = backup "audiobookshelf-state";
    homebox-state = backup "homebox-state";
  };

  # Only the original NUC may proxy legacy clients to these loopback backends.
  systemd.sockets = lib.mapAttrs' (
    name: app:
    lib.nameValuePair "${name}-legacy" {
      wantedBy = [ "sockets.target" ];
      unitConfig.ConditionPathExists = live name;
      listenStreams = [ "100.91.49.46:${toString (app.port + 10000)}" ];
      socketConfig = {
        FreeBind = true;
        IPAddressDeny = "any";
        IPAddressAllow = lan.nuc.tailscale;
      };
    }
  ) apps;
  networking.firewall.interfaces.tailscale0.allowedTCPPorts = lib.mapAttrsToList (
    _: app: app.port + 10000
  ) apps;
  systemd.services = lib.mkMerge (
    lib.mapAttrsToList (name: app: {
      ${name}.unitConfig = {
        ConditionPathExists = live name;
        ConditionFileNotEmpty = "/var/lib/${name}/${app.database}";
      };
      "${name}-legacy".serviceConfig = {
        DynamicUser = true;
        ExecStart = "${config.systemd.package}/lib/systemd/systemd-socket-proxyd 127.0.0.1:${toString app.port}";
      };
      "tailscale-${name}" = {
        wantedBy = [ "${name}.service" ];
        partOf = [ "${name}.service" ];
        after = [
          "${name}.service"
          "tailscaled.service"
        ];
        unitConfig.ConditionPathExists = live name;
        serviceConfig = {
          Type = "oneshot";
          RemainAfterExit = true;
          Restart = "on-failure";
          RestartSec = "5s";
          ExecStop = "${pkgs.tailscale}/bin/tailscale serve clear svc:${name}";
        };
        script = ''
          ${pkgs.curl}/bin/curl -fsS --retry 20 --retry-connrefused --retry-delay 2 --max-time 5 -o /dev/null http://127.0.0.1:${toString app.port}/
          exec ${pkgs.tailscale}/bin/tailscale serve --bg --service=svc:${name} --https=443 http://127.0.0.1:${toString app.port}
        '';
      };
    }) apps
    ++ [
      {
        homebox.serviceConfig.EnvironmentFile = config.age.secrets.homebox-env.path;
        restic-backups-audiobookshelf-state.unitConfig.ConditionPathExists = live "audiobookshelf";
        restic-backups-homebox-state.unitConfig.ConditionPathExists = live "homebox";
      }
    ]
  );
}
