{
  config,
  lib,
  pkgs,
  productionConfig,
  ...
}:
let
  containers = productionConfig.virtualisation.oci-containers.containers;
  apps = (import ../nuc/_lib/household-apps.nix) // {
    speedtest-tracker = {
      unit = "podman-speedtest-tracker";
      port = productionConfig.modules.services.speedtest-tracker.port;
      database = "database.sqlite";
      probe = "/admin/login";
    };
    music-assistant = {
      unit = "podman-music-assistant";
      port = productionConfig.modules.services.music-assistant.port;
      database = "library.db";
      requiredFiles = [
        "auth.db"
        "settings.json"
      ];
    };
  };
  lan = builtins.fromJSON (builtins.readFile ../home-network.json);
  inherit (lan.nuc-home) ethernet;
  legacyAddress = "192.168.1.222";
  lanProxies = {
    inherit (apps) audiobookshelf lubelogger speedtest-tracker;
  };
  # Music Assistant already listens on all addresses.
  lanPorts = map (app: toString app.port) (
    builtins.attrValues lanProxies ++ [ apps.music-assistant ]
  );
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
    speedtest-tracker-env.file = ./secrets/speedtest-tracker-env.age;
  };
  virtualisation.podman.enable = true;
  virtualisation.oci-containers = {
    backend = "podman";
    # Use only the locally imported production images during the handoff.
    containers.speedtest-tracker = {
      inherit (containers.speedtest-tracker) environment volumes;
      image = "18be259c35fba2d2d0aa2ec91748a59e442378151588bc4bf6fbb72c42e1cafe";
      pull = "never";
      ports = [ "127.0.0.1:${toString apps.speedtest-tracker.port}:80" ];
      environmentFiles = [ config.age.secrets.speedtest-tracker-env.path ];
    };
    containers.music-assistant = {
      inherit (containers.music-assistant) volumes extraOptions;
      image = "2f3ea555b34c011bee48c90ef5ee44e2a032a70db318fe212b888a62e7d34f04";
      pull = "never";
    };
  };
  networking.firewall.interfaces.eno1.allowedTCPPorts = [ 8097 ];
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
  age.secrets.audiobooks-r2-env.file = ./secrets/audiobooks-r2-env.age;
  services.restic.backups = {
    audiobooks = backup "audiobooks" // {
      user = "emiller";
      environmentFile = config.age.secrets.audiobooks-r2-env.path;
    };
    home-controllers = {
      environmentFile = config.age.secrets.nuc-r2-env.path;
      paths = [
        "/var/lib/private/matter-server"
        "/var/lib/homebridge"
      ];
      extraBackupArgs = [
        "--tag"
        "home-controllers"
      ];
      timerConfig.OnCalendar = "*-*-* 00:30:00";
    };
    home-assistant-state = {
      environmentFile = config.age.secrets.nuc-r2-env.path;
      paths = [
        "/var/lib/hass"
        "/var/lib/family-ops-home-assistant"
        "/var/backup/hass/recorder.dump"
      ];
      exclude = [ "/var/lib/hass/home-assistant.log*" ];
      extraBackupArgs = [
        "--tag"
        "home-assistant-state"
      ];
      timerConfig.OnCalendar = "*-*-* 00:20:00";
      backupPrepareCommand = ''
        set -eu
        umask 077
        ${pkgs.coreutils}/bin/install -d -m 0700 /var/backup/hass
        dump=$(${pkgs.coreutils}/bin/mktemp /var/backup/hass/recorder.dump.XXXXXX)
        trap '${pkgs.coreutils}/bin/rm -f "$dump"' EXIT
        ${pkgs.util-linux}/bin/runuser -u postgres -- ${config.services.postgresql.package}/bin/pg_dump -Fc hass > "$dump"
        ${pkgs.coreutils}/bin/mv "$dump" /var/backup/hass/recorder.dump
      '';
    };
    audiobookshelf-state = backup "audiobookshelf-state";
    homebox-state = backup "homebox-state";
    music-assistant-state = backup "music-assistant-state";
    speedtest-tracker-state = {
      environmentFile = config.age.secrets.nuc-r2-env.path;
      paths = [ "/var/lib/speedtest-tracker" ];
      timerConfig.OnCalendar = "*-*-* 00:40:00";
    };
  };

  # Keep .61 primary for outbound traffic. The gateway reserves .222 for this NIC.
  networking.interfaces.${ethernet}.ipv4.addresses = lib.mkAfter [
    {
      address = legacyAddress;
      prefixLength = 32;
    }
  ];
  networking.firewall.extraCommands = ''
    iptables -I nixos-fw 1 -i ${ethernet} -d ${legacyAddress} -p tcp -m multiport --dports ${lib.concatStringsSep "," lanPorts} -j nixos-fw-accept
  '';
  systemd.sockets = lib.mapAttrs' (
    name: app:
    lib.nameValuePair "nuc-lan-${toString app.port}" {
      wantedBy = [ "sockets.target" ];
      unitConfig.ConditionPathExists = live name;
      listenStreams = [ "${legacyAddress}:${toString app.port}" ];
      socketConfig = {
        FreeBind = true;
        BindToDevice = ethernet;
      };
    }
  ) lanProxies;
  systemd.services = lib.mkMerge (
    lib.mapAttrsToList (name: app: {
      ${app.unit or name}.unitConfig = {
        ConditionPathExists = live name;
        ConditionFileNotEmpty = map (file: "/var/lib/${name}/${file}") (
          [ app.database ] ++ (app.requiredFiles or [ ])
        );
      };
      "tailscale-${name}" = {
        wantedBy = [ "${app.unit or name}.service" ];
        partOf = [ "${app.unit or name}.service" ];
        after = [
          "${app.unit or name}.service"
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
          ${pkgs.curl}/bin/curl -fsS --retry 20 --retry-connrefused --retry-delay 2 --max-time 5 -o /dev/null http://127.0.0.1:${toString app.port}${app.probe or "/"}
          exec ${pkgs.tailscale}/bin/tailscale serve --bg --service=svc:${name} --https=443 http://127.0.0.1:${toString app.port}
        '';
      };
    }) apps
    ++ lib.mapAttrsToList (_: app: {
      "nuc-lan-${toString app.port}".serviceConfig = {
        DynamicUser = true;
        ExecStart = "${config.systemd.package}/lib/systemd/systemd-socket-proxyd 127.0.0.1:${toString app.port}";
      };
    }) lanProxies
    ++ [
      {
        homebox.serviceConfig.EnvironmentFile = config.age.secrets.homebox-env.path;
        restic-backups-music-assistant-state.unitConfig.ConditionPathExists = live "music-assistant";
        restic-backups-speedtest-tracker-state.unitConfig.ConditionPathExists = live "speedtest-tracker";
        restic-backups-home-controllers.unitConfig.ConditionPathExists = [
          (live "matter")
          (live "homebridge")
        ];
        restic-backups-home-assistant-state.unitConfig.ConditionPathExists = live "home";
        restic-backups-audiobookshelf-state.unitConfig.ConditionPathExists = live "audiobookshelf";
        restic-backups-homebox-state.unitConfig.ConditionPathExists = live "homebox";
      }
    ]
  );
}
