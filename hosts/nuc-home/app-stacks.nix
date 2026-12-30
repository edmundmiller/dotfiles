{
  config,
  lib,
  pkgs,
  productionConfig,
  productionPackages,
  ...
}:
let
  inherit (productionConfig.modules.services) latitude open-wearables sparkyfitness;
  images = builtins.fromJSON (builtins.readFile ./app-stack-images.json);
  live = name: "/var/lib/nuc-cutover/${name}-live";
  compose = "${productionPackages.unstable.docker-compose}/bin/docker-compose";
  podman = "${config.virtualisation.podman.package}/bin/podman";
  volume = name: "/var/lib/containers/storage/volumes/latitude_${name}_data/_data";
  sparkyCompose = pkgs.writeText "sparkyfitness-compose.yml" sparkyfitness.generatedCompose;
  stacks = {
    latitude = {
      unit = "latitude-compose";
      dir = latitude.dataDir;
      args = "--env-file .env.production -f docker-stack.yml";
      files = [
        config.age.secrets.latitude-env.path
        "${latitude.dataDir}/.env.production"
        "${latitude.dataDir}/docker-stack.yml"
        "${latitude.dataDir}/docker/init-db.sh"
        "${latitude.dataDir}/docker/seaweedfs/init.sh"
        "${latitude.dataDir}/docker/clickhouse/storage.xml"
        "${volume "postgres"}/PG_VERSION"
        "${volume "clickhouse"}/uuid"
        "${volume "seaweedfs"}/vol_dir.uuid"
        "${volume "redis_bullmq"}/appendonlydir/appendonly.aof.manifest"
      ];
      directories = [ (volume "redis") ];
    };
    open-wearables = {
      unit = "open-wearables";
      dir = open-wearables.dataDir;
      args = "-f docker-compose.nuc.yml";
      files = map (file: "${open-wearables.dataDir}/${file}") [
        "docker-compose.nuc.yml"
        "backend/config/.env"
        ".state/secret_key"
        ".state/admin_password"
        "postgres/PG_VERSION"
        "redis/dump.rdb"
      ];
    };
    sparkyfitness = {
      unit = "sparkyfitness";
      dir = "/var/lib/sparkyfitness";
      args = "--env-file ${config.age.secrets.sparkyfitness-env.path} -f ${sparkyCompose}";
      files = [
        config.age.secrets.sparkyfitness-env.path
        "/var/lib/sparkyfitness/postgresql/18/docker/PG_VERSION"
      ];
      directories = [
        "/var/lib/sparkyfitness/backup"
        "/var/lib/sparkyfitness/uploads"
      ];
    };
  };

  # Use the transferred Compose inputs verbatim. The production setup units would
  # overwrite the env files, reset the Wearables checkout and rebuild its image.
  # Avoid always/unless-stopped: podman-restart could bypass the cutover marker.
  override =
    name:
    pkgs.writeText "${name}-cutover.yml" (
      "services:\n"
      + lib.concatStrings (
        lib.mapAttrsToList (
          service: id:
          let
            policy = if service == "migrations" then "no" else "on-failure";
          in
          "  ${service}:\n"
          + "    image: localhost/nuc-cutover:${id}\n"
          + "    restart: '${policy}'\n"
          + lib.optionalString (name == "latitude") (
            "    deploy: !reset null\n"
            + lib.optionalString (service == "redis") "    volumes: [redis_data:/data]\n"
          )
          + lib.optionalString (name == "open-wearables" && service == "app") (
            "    build: !reset null\n"
            + "    ports: !override ['127.0.0.1:${toString open-wearables.backendPort}:8000']\n"
          )
        ) images.${name}
      )
      + lib.optionalString (name == "latitude") ''
        volumes:
          postgres_data: { external: true, name: latitude_postgres_data }
          clickhouse_data: { external: true, name: latitude_clickhouse_data }
          seaweedfs_data: { external: true, name: latitude_seaweedfs_data }
          redis_bullmq_data: { external: true, name: latitude_redis_bullmq_data }
          # The source redis container has an anonymous /data volume, unlike BullMQ.
          redis_data: { external: true, name: latitude_redis_data }
      ''
    );
  stackService =
    name: stack:
    let
      command = "${compose} --project-name ${name} ${stack.args} -f ${override name}";
    in
    lib.nameValuePair stack.unit {
      wantedBy = [ "multi-user.target" ];
      after = [
        "podman.socket"
        "network-online.target"
      ];
      wants = [ "network-online.target" ];
      requires = [ "podman.socket" ];
      environment.DOCKER_HOST = "unix:///run/podman/podman.sock";
      unitConfig = {
        ConditionPathExists = live name;
        ConditionFileNotEmpty = stack.files;
      }
      // lib.optionalAttrs (stack ? directories) {
        ConditionPathIsDirectory = stack.directories;
      };
      preStart = ''
        for id in ${lib.escapeShellArgs (lib.unique (builtins.attrValues images.${name}))}; do
          actual=$(${podman} image inspect --format '{{.Id}}' "localhost/nuc-cutover:$id")
          test "''${actual#sha256:}" = "$id"
        done
      '';
      serviceConfig = {
        WorkingDirectory = stack.dir;
        Type = "oneshot";
        RemainAfterExit = true;
        ExecStart =
          "${command} up -d --no-build --pull never --remove-orphans"
          + lib.optionalString (name == "sparkyfitness") " --wait --wait-timeout 180";
        ExecStop = "${command} down --timeout 60";
        TimeoutStartSec = "30min";
        TimeoutStopSec = "5min";
      };
    };
  proxy =
    name: service: port: probe:
    let
      unit = "${stacks.${name}.unit}.service";
      url = "http://127.0.0.1:${toString port}";
    in
    {
      wantedBy = [ unit ];
      partOf = [ unit ];
      after = [
        unit
        "tailscaled.service"
      ];
      wants = [ "tailscaled.service" ];
      unitConfig.ConditionPathExists = live name;
      serviceConfig = {
        Type = "oneshot";
        RemainAfterExit = true;
        Restart = "on-failure";
        RestartSec = "5s";
        ExecStop = "${pkgs.tailscale}/bin/tailscale serve clear svc:${service}";
      };
      script = ''
        ${pkgs.systemd}/bin/systemctl is-active --quiet ${lib.escapeShellArg unit}
        ${pkgs.curl}/bin/curl -fsS --retry 20 --retry-connrefused --retry-delay 2 --max-time 5 -o /dev/null ${
          lib.escapeShellArg (url + probe)
        }
        exec ${pkgs.tailscale}/bin/tailscale serve --bg --service=${lib.escapeShellArg "svc:${service}"} --https=443 ${lib.escapeShellArg url}
      '';
    };
  appleGuard.unitConfig.ConditionPathExists = live "open-wearables";
  backupGuard.unitConfig.ConditionPathExists = live "sparkyfitness";
in
{
  age.secrets = {
    latitude-env.file = ./secrets/latitude-env.age;
    apple-health-sync-ping-url.file = ./secrets/apple-health-sync-ping-url.age;
    sparkyfitness-env.file = ./secrets/sparkyfitness-env.age;
  };
  virtualisation.podman.enable = true;
  services.restic.backups.sparkyfitness-state = {
    inherit (productionConfig.services.restic.backups.sparkyfitness-state)
      paths
      extraBackupArgs
      timerConfig
      backupPrepareCommand
      backupCleanupCommand
      pruneOpts
      ;
    environmentFile = config.age.secrets.nuc-r2-env.path;
  };
  systemd.timers = {
    apple-health-sync-check = appleGuard // {
      wantedBy = [ "timers.target" ];
      inherit (productionConfig.systemd.timers.apple-health-sync-check) timerConfig;
    };
    restic-backups-sparkyfitness-state = backupGuard;
  };
  systemd.services = lib.mapAttrs' stackService stacks // {
    apple-health-sync-check = appleGuard // {
      after = [
        "open-wearables.service"
        "network-online.target"
      ];
      path = [
        config.virtualisation.podman.package
        pkgs.curl
        pkgs.coreutils
      ];
      serviceConfig = {
        Type = "oneshot";
        LoadCredential = "ping-url:${config.age.secrets.apple-health-sync-ping-url.path}";
        TimeoutStartSec = "90s";
      };
      script = builtins.readFile ../../modules/services/open-wearables/check-apple-health-sync.sh;
    };
    restic-backups-sparkyfitness-state = backupGuard;
    tailscale-latitude-web =
      proxy "latitude" latitude.tailscaleServices.webName latitude.webPort
        "/api/health";
    tailscale-latitude-api =
      proxy "latitude" latitude.tailscaleServices.apiName latitude.apiPort
        "/health";
    tailscale-latitude-ingest =
      proxy "latitude" latitude.tailscaleServices.ingestName latitude.ingestPort
        "/health";
    tailscale-open-wearables =
      proxy "open-wearables" open-wearables.tailscaleService.serviceName open-wearables.backendPort
        "/docs";
    tailscale-sparkyfitness =
      proxy "sparkyfitness" sparkyfitness.tailscaleService.serviceName sparkyfitness.port
        "/";
  };
}
