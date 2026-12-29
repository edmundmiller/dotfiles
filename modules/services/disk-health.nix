{
  config,
  lib,
  pkgs,
  isDarwin,
  ...
}:
let
  source = ../../hosts/shared/disk-health;
  packages = import (source + "/scrutiny-packages.nix") { inherit pkgs; };
  lan = builtins.fromJSON (builtins.readFile ../../hosts/home-network.json);
  inventory = lib.filterAttrs (name: _: lan ? ${name}) (
    builtins.fromJSON (builtins.readFile (source + "/inventory.json"))
  );
  collectorId = host: lan.${host}.installationId or host;
  collectors = lib.mapAttrs' (host: disks: lib.nameValuePair (collectorId host) disks) inventory;
  address = host: if host == "nuc" then "127.0.0.1" else lan.${host}.lan;
  # Only the collector protocol crosses the LAN. Neither dashboard nor admin API does.
  ingest = pkgs.writeText "disk-ingest.conf" ''
    daemon off;
    pid nginx.pid;
    error_log stderr warn;
    events {}
    http {
      access_log off;
      client_body_temp_path body;
      proxy_temp_path proxy;
      fastcgi_temp_path fastcgi;
      scgi_temp_path scgi;
      uwsgi_temp_path uwsgi;
      server {
        listen 127.0.0.1:18381;
        listen ${lan.nuc.lan}:18381;
        location / { return 404; }
        location = /health {
          allow 127.0.0.1; deny all;
          default_type application/json;
          alias /run/disk-heartbeat/health.json;
        }
        location ~ ^/api/(devices/register|collector/error|device/[0-9a-f-]+/smart)$ {
          limit_except POST { deny all; }
          ${lib.concatMapStringsSep "\n" (host: "allow ${address host};") (
            builtins.attrNames inventory
          )}
          deny all;
          proxy_pass http://127.0.0.1:18080$uri;
        }
        ${lib.concatMapStringsSep "\n" (host: ''
          location = /${collectorId host}.json {
            root /run/disk-ingest;
            allow ${address host}; deny all;
            limit_except PUT { deny all; }
            client_max_body_size 64k;
            dav_methods PUT;
            dav_access user:rw group:r all:r;
          }
        '') (builtins.attrNames inventory)}
      }
    }
  '';
in
{
  options.modules.services.disk-health = {
    enable = lib.mkEnableOption "Scrutiny fleet reporting";
  }
  // lib.my.mkRegistry {
    gatus = {
      name = "Disk health";
      group = "Monitoring";
      order = 105;
      url = "http://127.0.0.1:18381/health";
      conditions = [
        "[STATUS] == 200"
        "[BODY].healthy == true"
      ];
    };
  };
  config = lib.optionalAttrs (!isDarwin) (
    lib.mkIf config.modules.services.disk-health.enable {
      services.scrutiny = {
        enable = true;
        package = packages.web;
        settings.web = {
          listen = {
            host = "127.0.0.1";
            port = 18080;
          };
          influxdb = {
            host = "127.0.0.1";
            org = "scrutiny";
            bucket = "metrics";
          };
        };
      };
      services.influxdb2.settings = {
        http-bind-address = "127.0.0.1:8086";
        reporting-disabled = true;
      };
      systemd.services.scrutiny.preStart = lib.mkAfter ''
        umask 077
        keys=/var/lib/scrutiny/influx.json
        if [ ! -e "$keys" ]; then
          ${pkgs.openssl}/bin/openssl rand -hex 48 | ${pkgs.jq}/bin/jq -R \
            '{token: .[:64], init_password: .[64:]}' > "$keys.tmp"
          mv "$keys.tmp" "$keys"
        fi
        file=/run/scrutiny/config.yaml
        ${pkgs.jq}/bin/jq -e --slurpfile keys "$keys" '.web.influxdb += $keys[0]' "$file" > "$file.tmp"
        mv "$file.tmp" "$file"
      '';
      networking.firewall.interfaces.${lan.nuc.ethernet}.allowedTCPPorts = [ 18381 ];
      systemd.services.disk-ingest = {
        wantedBy = [ "multi-user.target" ];
        after = [ "network-online.target" ];
        wants = [ "network-online.target" ];
        serviceConfig = {
          DynamicUser = true;
          RuntimeDirectory = "disk-ingest";
          ExecStart = "${pkgs.nginx}/bin/nginx -e stderr -p /run/disk-ingest/ -c ${ingest}";
          Restart = "on-failure";
          RestartSec = 10;
        };
      };
      systemd.timers.disk-fleet = {
        wantedBy = [ "timers.target" ];
        timerConfig = {
          OnCalendar = "*:0/5:45";
          AccuracySec = "5s";
          Persistent = true;
        };
      };
      # DynamicUser puts preserved runtime directories behind root-only /run/private.
      users.groups.disk-fleet = { };
      users.users.disk-fleet = {
        isSystemUser = true;
        group = "disk-fleet";
      };
      systemd.services.disk-fleet = {
        after = [
          "scrutiny.service"
          "disk-evidence.service"
        ];
        serviceConfig = {
          Type = "oneshot";
          User = "disk-fleet";
          ProtectSystem = "strict";
          ProtectHome = true;
          NoNewPrivileges = true;
          StateDirectory = "disk-fleet";
          RuntimeDirectory = "disk-fleet";
          RuntimeDirectoryPreserve = "yes";
          TimeoutStartSec = "2min";
        };
        script = ''
          cd /run/disk-fleet
          ${pkgs.python3}/bin/python3 -I ${source + "/fleet.py"} ${pkgs.writeText "disk-inventory.json" (builtins.toJSON collectors)} /run/disk-ingest > report.tmp
          mv report.tmp report.json
        '';
      };
    }
  );
}
