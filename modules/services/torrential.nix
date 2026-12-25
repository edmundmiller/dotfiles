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

      environment.systemPackages = [ pair ];

      # Same UID as qBittorrent, so the qb-egress nftables rule confines every
      # torrential socket to lo and the Mullvad-routed tailscale0.
      containers.qb.bindMounts = mkIf prowlarr {
        "/run/prowlarr-config.xml".hostPath = "/var/lib/private/prowlarr/config.xml";
      };
      containers.qb.config = {
        systemd.tmpfiles.rules = [
          "d ${downloads} 0775 qbittorrent ${mediaGroup} -"
        ];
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
