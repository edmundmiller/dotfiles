{
  config,
  lib,
  pkgs,
  productionConfig,
  productionPackages,
  ...
}:
let
  live = "/var/lib/nuc-cutover/media-live";
  gated.unitConfig.ConditionPathExists = live;
  guestState = "/var/lib/nixos-containers/qb/var/lib";
  apps = {
    sonarr = productionConfig.services.sonarr.dataDir;
    radarr = productionConfig.services.radarr.dataDir;
    prowlarr = "/var/lib/private/prowlarr";
  };
  # Reuse the guest definitions, not its evaluated system closure. This keeps
  # the VPN rules and UID in sync while allowing guest-side cutover guards.
  guestModule = path: {
    inherit
      (import path {
        config = productionConfig;
        pkgs = productionPackages;
        lib = lib // {
          my = { };
        };
        isDarwin = false;
      })
      config
      ;
  };
  # The home host already owns the three UNAS mounts.
  libraryModule = path: {
    inherit
      (import path {
        inherit lib pkgs;
        config = productionConfig;
      })
      users
      systemd
      ;
  };
in
{
  imports = [
    (libraryModule ../nuc/sonarr.nix)
    (libraryModule ../nuc/radarr.nix)
    ../nuc/arr-serve.nix
    (guestModule ../../modules/services/qb.nix)
    (guestModule ../../modules/services/torrential.nix)
  ];

  users.users.emiller.uid = productionConfig.users.users.emiller.uid;
  # qb declares this same v4.2 export as type nfs. Keep findmnt's nfs4 type.
  fileSystems."/data/media/downloads".fsType = lib.mkForce "nfs4";
  services = lib.mapAttrs (name: _: {
    inherit (productionConfig.services.${name}) enable package;
  }) apps;

  systemd.sockets.torrential-rpc = gated;
  systemd.services = lib.mkMerge (
    [
      {
        "container@qb" = {
          unitConfig = {
            ConditionPathExists = live;
            ConditionFileNotEmpty = [
              productionConfig.modules.services.qb.authKeyFile
              productionConfig.modules.services.qb.webuiCredentialsFile
              "${apps.prowlarr}/config.xml"
              "${guestState}/tailscale/tailscaled.state"
              "${guestState}/torrential/config/config.yaml"
              "${guestState}/torrential/state/state.db"
            ];
            # An empty queue is valid after the handoff.
            ConditionPathIsDirectory = "${guestState}/qBittorrent/qBittorrent/data/BT_backup";
          };
          preStart = lib.mkBefore ''
            test "$(${pkgs.util-linux}/bin/findmnt -rn -M /data/media/downloads -o SOURCE,FSTYPE)" = 'unas.home:/data/media/downloads nfs4'
          '';
        };
        qb-prowlarr-api = gated;
        torrential-rpc = gated;
      }
    ]
    ++ lib.mapAttrsToList (
      name: dir:
      let
        port = toString config.services.${name}.settings.server.port;
        service = productionConfig.modules.services.${name}.tailscaleService.serviceName;
      in
      {
        ${name}.unitConfig = {
          ConditionPathExists = live;
          ConditionFileNotEmpty = [
            "${dir}/config.xml"
            "${dir}/${name}.db"
          ];
        };
        "${name}-https" = gated;
        "tailscale-${name}" = {
          wantedBy = [ "${name}.service" ];
          partOf = [ "${name}.service" ];
          after = [
            "${name}.service"
            "tailscaled.service"
          ];
          unitConfig.ConditionPathExists = live;
          serviceConfig = {
            Type = "oneshot";
            RemainAfterExit = true;
            Restart = "on-failure";
            RestartSec = "5s";
            ExecStop = "${pkgs.tailscale}/bin/tailscale serve clear svc:${service}";
          };
          script = ''
            ${pkgs.curl}/bin/curl -fsS --retry 20 --retry-connrefused --retry-delay 2 --max-time 5 -o /dev/null http://127.0.0.1:${port}/ping
            exec ${pkgs.tailscale}/bin/tailscale serve --bg --service=${lib.escapeShellArg "svc:${service}"} --https=443 http://127.0.0.1:${port}
          '';
        };
      }
    ) apps
  );

  containers.qb = {
    # Mount the directory so removal of the marker also fences later timer runs.
    bindMounts."/var/lib/nuc-cutover" = {
      hostPath = "/var/lib/nuc-cutover";
      isReadOnly = true;
    };
    config.systemd = {
      targets.qb-workload = gated;
      timers.torrential-arr = gated;
      services = lib.genAttrs [
        "tailscaled"
        "tailscaled-autoconnect"
        "tailscaled-set"
        "qb-prowlarr-route"
        "qbittorrent"
        "qb-https"
        "qb-tailscale-serve"
        "torrential"
        "torrential-arr"
        "torrential-rpc"
      ] (_: gated);
    };
  };
}
