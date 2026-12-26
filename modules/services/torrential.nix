{
  config,
  lib,
  pkgs,
  isDarwin,
  ...
}:
with lib;
with lib.my;
let
  cfg = config.modules.services.torrential;
  qb = config.modules.services.qb;
  mediaGroup = config.users.users.${config.user.name}.group;
  home = "/var/lib/torrential";
  downloads = "/data/media/downloads/torrential";
  inbox = "/var/lib/torrential-arr";
  apps = filter (app: config.modules.services.${app}.enable) [
    "sonarr"
    "radarr"
    "prowlarr"
  ];
  transmission = config.modules.services.sonarr.enable || config.modules.services.radarr.enable;
  port = 47919;
  # The engine edits config.yaml itself (settings, indexer keys), so Nix seeds
  # it once instead of owning it.
  seedConfig = pkgs.writeText "torrential-config.yaml" ''
    downloads:
      dir: ${downloads}
    updates: off
    ffmpeg:
      fetch: false
    server: true
    torrent_interface: tailscale0
    public_address: http://${cfg.hostName}:${toString port}
  '';
  prowlarr = config.modules.services.prowlarr.enable;
  # Indexers in config.yaml name PROWLARR_API_KEY with api_key_env, so the key
  # stays in Prowlarr's own config instead of argv or torrential's config.
  engine = pkgs.writeShellScript "torrential-engine" ''
    if [ -r "$CREDENTIALS_DIRECTORY/prowlarr" ]; then
      PROWLARR_API_KEY=$(${pkgs.gnused}/bin/sed -nE 's:.*<ApiKey>([^<]*)</ApiKey>.*:\1:p' "$CREDENTIALS_DIRECTORY/prowlarr")
      export PROWLARR_API_KEY
    fi
    exec ${getExe pkgs.my.torrential} engine run --server
  '';
  # Pair a phone or browser from the NUC: `sudo torrential-pair`.
  pair = pkgs.writeShellApplication {
    name = "torrential-pair";
    text = ''
      exec ${pkgs.nixos-container}/bin/nixos-container run qb -- \
        ${pkgs.util-linux}/bin/runuser -u qbittorrent -- \
        ${pkgs.coreutils}/bin/env TORRENTIAL_HOME=${home} HOME=${home} \
        ${getExe pkgs.my.torrential} devices add "$@"
    '';
  };
in
{
  options.modules.services.torrential = {
    enable = mkBoolOpt false;
    hostName = mkOpt types.str "qb-downloads.cinnamon-rooster.ts.net";
  };

  config = optionalAttrs (!isDarwin) (
    mkIf cfg.enable {
      assertions = [
        {
          assertion = qb.enable;
          message = "torrential runs inside the qb container to share its Mullvad-only egress; enable modules.services.qb.";
        }
      ];

      environment.systemPackages = [
        pair
        (pkgs.writeShellScriptBin "torrential-arr-setup" ''
          exec ${pkgs.python3}/bin/python3 ${./torrential-setup.py} ${escapeShellArgs apps}
        '')
      ];

      # Keep tracker credentials off the NAS. DynamicUser Prowlarr only needs
      # access to its local drop box, not membership in the media group.
      users.groups.torrential-drop = mkIf prowlarr { };
      systemd.services.prowlarr.serviceConfig = mkIf prowlarr {
        SupplementaryGroups = [ "torrential-drop" ];
        ReadWritePaths = [ "${inbox}/prowlarr" ];
      };
      systemd.tmpfiles.rules = [
        "d ${inbox} 0711 ${config.user.name} - -"
      ]
      ++ concatMap (app: [
        "d ${inbox}/${app} 2770 ${config.user.name} ${
          if app == "prowlarr" then "torrential-drop" else app
        } -"
        "a+ ${inbox}/${app} - - - - default:user:${config.user.name}:r-x"
      ]) apps;

      # Bridge host loopback to the container without opening a tailnet port
      # or making an exception to qb's egress policy.
      systemd.sockets.torrential-rpc = mkIf transmission {
        wantedBy = [ "sockets.target" ];
        listenStreams = [ "127.0.0.1:47920" ];
      };
      systemd.services.torrential-rpc = mkIf transmission {
        serviceConfig = {
          User = config.user.name;
          ExecStart = "${config.systemd.package}/lib/systemd/systemd-socket-proxyd ${inbox}/transmission.sock";
        };
      };

      # Same UID as qBittorrent, so the qb-egress nftables rule confines every
      # torrential socket to lo and the Mullvad-routed tailscale0.
      containers.qb.bindMounts = {
        "/run/prowlarr-config.xml" = mkIf prowlarr {
          hostPath = "/var/lib/private/prowlarr/config.xml";
        };
        ${inbox} = {
          hostPath = inbox;
          isReadOnly = false;
        };
      };
      containers.qb.config = {
        systemd.tmpfiles.rules = [
          "d ${downloads} 0775 qbittorrent ${mediaGroup} -"
        ];
        systemd.services.torrential-rpc = mkIf transmission {
          wantedBy = [ "qb-workload.target" ];
          after = [ "torrential.service" ];
          serviceConfig = {
            User = "qbittorrent";
            Group = mediaGroup;
            UMask = "0002";
            ExecStart = "${pkgs.python3}/bin/python3 ${./torrential-arr.py} serve";
            IPAddressDeny = "any";
            IPAddressAllow = "localhost";
            Restart = "on-failure";
          };
        };
        # Keep draining the original inboxes during cutover and rollback.
        systemd.timers.torrential-arr = {
          wantedBy = [ "qb-workload.target" ];
          timerConfig = {
            OnActiveSec = "15s";
            OnUnitInactiveSec = "15s";
            AccuracySec = "2s";
          };
        };
        systemd.services.torrential-arr = {
          after = [ "torrential.service" ];
          requisite = [ "torrential.service" ];
          serviceConfig = {
            Type = "oneshot";
            User = "qbittorrent";
            Group = mediaGroup;
            UMask = "0002";
            ExecStart = "${pkgs.python3}/bin/python3 ${./torrential-arr.py} ${concatStringsSep " " apps}";
            IPAddressDeny = "any";
            IPAddressAllow = "localhost";
          };
        };
        systemd.services.torrential = {
          description = "torrential streaming torrent engine";
          wantedBy = [ "qb-workload.target" ];
          requires = [
            "nftables.service"
            "tailscaled-set.service"
          ];
          after = [
            "nftables.service"
            "tailscaled-set.service"
          ];
          bindsTo = [
            "nftables.service"
            "tailscaled.service"
          ];
          path = [ pkgs.ffmpeg-headless ];
          environment = {
            TORRENTIAL_HOME = home;
            HOME = home;
          };
          preStart = ''
            [ -e ${home}/config/config.yaml ] || install -Dm600 ${seedConfig} ${home}/config/config.yaml
            ${pkgs.curl}/bin/curl --fail --silent --show-error --max-time 20 \
              https://am.i.mullvad.net/json | ${pkgs.jq}/bin/jq --exit-status \
              '.mullvad_exit_ip == true' >/dev/null
          '';
          serviceConfig = {
            ExecStart = engine;
            LoadCredential = mkIf prowlarr [ "prowlarr:/run/prowlarr-config.xml" ];
            User = "qbittorrent";
            Group = mediaGroup;
            StateDirectory = "torrential";
            StateDirectoryMode = "0700";
            UMask = "0002";
            Restart = "on-failure";
            BindReadOnlyPaths = [
              "${pkgs.writeText "torrential-resolv.conf" "nameserver 100.100.100.100\n"}:/etc/resolv.conf"
            ];
          };
        };
      };
    }
  );
}
