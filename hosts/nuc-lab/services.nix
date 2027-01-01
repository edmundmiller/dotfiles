{
  config,
  lib,
  pkgs,
  productionConfig,
  productionPackages,
  ...
}:
let
  lan = builtins.fromJSON (builtins.readFile ../home-network.json);
  books = (import ../nuc/_lib/household-apps.nix).audiobookshelf;
  marker = name: "/var/lib/nuc-cutover/${name}-live";
  booksGuard.unitConfig.ConditionPathExists = marker "audiobookshelf";
  jellyfinGuard.unitConfig.ConditionPathExists = marker "jellyfin";
  backup = name: secret: {
    inherit (productionConfig.services.restic.backups.${name})
      paths
      exclude
      timerConfig
      user
      ;
    environmentFile = config.age.secrets.${secret}.path;
    pruneOpts = [ ];
  };
  stream = name: port: probe: {
    wantedBy = [ "${name}.service" ];
    bindsTo = [ "${name}.service" ];
    after = [
      "${name}.service"
      "tailscaled.service"
    ];
    unitConfig.ConditionPathExists = marker name;
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
      Restart = "on-failure";
      RestartSec = "5s";
      ExecStop = "${pkgs.tailscale}/bin/tailscale serve clear svc:${name}";
    };
    script = ''
      ${pkgs.curl}/bin/curl -fsS --retry 20 --retry-connrefused --retry-delay 2 --max-time 5 -o /dev/null http://127.0.0.1:${toString port}${probe}
      exec ${pkgs.tailscale}/bin/tailscale serve --bg --service=svc:${name} --https=443 http://127.0.0.1:${toString port}
    '';
  };
  # Restore each directory before activation. Never create sources on bare root.
  state = [
    "nuc-cutover"
    "audiobookshelf"
    "jellyfin-12"
    "sonarr"
    "radarr"
    "private/prowlarr"
    "nixos-containers"
    "torrential-arr"
    "containers"
    "sparkyfitness"
    "open-wearables"
    "latitude"
  ];
  guarded = dirs: {
    unitConfig.RequiresMountsFor = map (dir: "/var/lib/${dir}") ([ "nuc-cutover" ] ++ dirs);
    unitConfig.ConditionPathIsMountPoint = "/srv/workloads";
  };
in
{
  imports = [
    ../nuc-home/media.nix
    ../nuc-home/app-stacks.nix
    ../nuc/audiobookshelf.nix
    ../nuc/jellyfin.nix
  ];
  time.timeZone = "America/Chicago";
  nixpkgs.overlays = [ (_: _: { inherit (productionPackages) unstable; }) ];
  services.tailscale.enable = true;
  networking.hosts.${lan.unas.lan} = [ "unas.home" ];
  fileSystems =
    lib.listToAttrs (
      map (
        dir:
        lib.nameValuePair "/var/lib/${dir}" {
          device = "/srv/workloads/${dir}";
          fsType = "none";
          # Finish these attempts before timers, sockets and tmpfiles inspect state.
          options = [
            "bind"
            "nofail"
            "x-systemd.requires=/srv/workloads"
            "x-systemd.requires=lab-directories.service"
            "x-systemd.before=local-fs.target"
          ];
        }
      ) state
    )
    // {
      "/data/media/downloads".options = [ "nofail" ];
    }
    // lib.genAttrs [ "/data/media/video/movies" "/data/media/video/shows" ] (mount: {
      device = "unas.home:${mount}";
      fsType = "nfs4";
      options = [
        "nfsvers=4.2"
        "hard"
        "_netdev"
        "nofail"
        "x-systemd.mount-timeout=30s"
      ];
    });
  age.identityPaths = [ "/persist/ssh_host_ed25519_key" ];
  age.secrets =
    lib.genAttrs
      [
        "apple-health-sync-ping-url"
        "audiobooks-r2-env"
        "latitude-env"
        "nuc-r2-env"
        "qb-tailscale-auth"
        "qb-webui"
        "sparkyfitness-env"
      ]
      (name: {
        file = lib.mkForce "/persist/lab-transfer/credentials/${name}.age";
      });
  users.users.emiller.extraGroups = [ "audiobookshelf" ];
  services.audiobookshelf = {
    enable = true;
    host = "127.0.0.1";
    inherit (books) port;
    inherit (productionConfig.services.audiobookshelf) package;
  };
  services.jellyfin.enable = true;
  services.restic.backups = {
    audiobooks = backup "audiobooks" "audiobooks-r2-env";
    audiobookshelf-state = backup "audiobookshelf-state" "nuc-r2-env";
  };
  systemd.timers.restic-backups-audiobooks = booksGuard;
  systemd.timers.restic-backups-audiobookshelf-state = booksGuard;
  systemd.services = lib.mkMerge [
    {
      lab-directories = {
        unitConfig = {
          DefaultDependencies = false;
          RequiresMountsFor = [ "/srv/workloads" ];
        };
        serviceConfig = {
          Type = "oneshot";
          RemainAfterExit = true;
        };
        script = ''
          test "$(${pkgs.util-linux}/bin/findmnt -M /srv/workloads -no FSROOT)" = /@workloads
          cd /srv/workloads
          umask 077
          ${pkgs.coreutils}/bin/mkdir -p ${lib.escapeShellArgs state}
        '';
      };
      apple-health-sync-check.wants = [ "network-online.target" ];
      audiobookshelf = booksGuard;
      restic-backups-audiobooks = booksGuard;
      restic-backups-audiobookshelf-state = booksGuard;
      tailscale-audiobookshelf = stream "audiobookshelf" books.port "/";
      jellyfin = jellyfinGuard;
      # Never run the old 10-to-12 migration against a restored database.
      jellyfin-prepare-12.unitConfig.ConditionPathExists = lib.mkForce [
        (marker "jellyfin")
        productionConfig.systemd.services.jellyfin-prepare-12.unitConfig.ConditionPathExists
      ];
      jellyfin-playback-check = jellyfinGuard;
      jellyfin-network-check = jellyfinGuard;
      tailscale-jellyfin = stream "jellyfin" 8096 "/health";
    }
    {
      audiobookshelf.unitConfig.ConditionFileNotEmpty = "/var/lib/audiobookshelf/${books.database}";
      # Only the already migrated Jellyfin 12 tree may start here.
      jellyfin.unitConfig.ConditionFileNotEmpty = [
        "/var/lib/jellyfin-12/live/config/system.xml"
        "/var/lib/jellyfin-12/live/data/jellyfin.db"
      ];
      jellyfin-network-check.after = [ "tailscale-jellyfin.service" ];
    }
    {
      audiobookshelf = guarded [ "audiobookshelf" ];
      restic-backups-audiobookshelf-state = guarded [ "audiobookshelf" ];
      jellyfin-prepare-12 = guarded [ "jellyfin-12" ];
      jellyfin = guarded [ "jellyfin-12" ];
      sonarr = guarded [
        "sonarr"
        "torrential-arr"
      ];
      radarr = guarded [
        "radarr"
        "torrential-arr"
      ];
      prowlarr = guarded [
        "private/prowlarr"
        "torrential-arr"
      ];
      "container@qb" = guarded [
        "nixos-containers"
        "private/prowlarr"
        "torrential-arr"
      ];
      podman = guarded [ "containers" ];
      sparkyfitness = guarded [
        "containers"
        "sparkyfitness"
      ];
      restic-backups-sparkyfitness-state = guarded [ "sparkyfitness" ];
      open-wearables = guarded [
        "containers"
        "open-wearables"
      ];
      latitude-compose = guarded [
        "containers"
        "latitude"
      ];
    }
  ];
}
