{
  lib,
  pkgs,
  productionConfig,
  productionPackages,
  ...
}:
let
  live = "/var/lib/nuc-cutover/monitoring-live";
  guarded.unitConfig.ConditionPathExists = live;
  production = productionConfig.modules.services;
  homepage = productionConfig.services.homepage-dashboard;
  gatusPort = production.gatus.port;

  # Change only the destination, not probe identities, conditions or alert routes.
  # HA Runtime and the delivery queues have dedicated local health listeners.
  probePaths = {
    jellyfin = "/health";
    sonarr = "/ping";
    radarr = "/ping";
    prowlarr = "/ping";
    lubelogger = "/";
    speedtest-tracker = "/admin/login";
    open-wearables = "/docs";
    audiobookshelf = "/";
    music-assistant = "/";
    agentsview = "/";
  };
  serviceProbe = svc: path: {
    registry.gatus.url = "https://${svc.tailscaleService.serviceName}.cinnamon-rooster.ts.net${path}";
  };
  registry = lib.recursiveUpdate production (
    (lib.mapAttrs (name: path: serviceProbe production.${name} path) probePaths)
    // {
      hass = serviceProbe production.hass "/manifest.json" // {
        homebridge = serviceProbe production.hass.homebridge "/";
      };
    }
  );

  # Reuse the wrappers' definitions, not evaluated systemd units (which already
  # include NixOS-generated scripts). The spare doesn't import dotfiles options.
  productionModule =
    path:
    let
      definition =
        (import path {
          config.modules.services = registry;
          lib = lib // {
            my = { };
          };
          pkgs = productionPackages;
          isDarwin = false;
        }).config;
    in
    # Only unwrap the outer mkIf cfg.enable. NixOS evaluates nested conditions.
    assert lib.assertMsg (
      definition._type == "if" && definition.condition
    ) "Expected enabled production monitoring wrapper: ${toString path}";
    definition.content;
  gatus = productionModule ../../modules/services/gatus;
  dashboard = productionModule ../../modules/services/homepage.nix;
  disks = productionModule ../../modules/services/disk-health.nix;
  timers = [
    "gatus-healthcheck-ping"
    "disk-fleet"
  ];
  proxy = name: unit: port: probe: {
    wantedBy = [ "${unit}.service" ];
    partOf = [ "${unit}.service" ];
    after = [
      "${unit}.service"
      "tailscaled.service"
    ];
    wants = [ "tailscaled.service" ];
    unitConfig.ConditionPathExists = live;
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
      Restart = "on-failure";
      RestartSec = "5s";
      ExecStop = "${pkgs.tailscale}/bin/tailscale serve clear svc:${name}";
    };
    script = ''
      ${pkgs.curl}/bin/curl -fsS --retry 20 --retry-connrefused --retry-delay 2 --max-time 5 -o /dev/null http://localhost:${toString port}${probe}
      exec ${pkgs.tailscale}/bin/tailscale serve --bg --service=svc:${name} --https=443 http://localhost:${toString port}
    '';
  };

  lan = builtins.fromJSON (builtins.readFile ../home-network.json);
  inventory = builtins.fromJSON (builtins.readFile ../shared/disk-health/inventory.json);
  collectors = builtins.attrNames (builtins.intersectAttrs lan inventory);
  # The old hub is now a remote collector. Preserve installation IDs and
  # authenticate evidence PUTs by source address, not a caller-supplied header.
  ingest = pkgs.writeText "monitoring-disk-ingest.conf" ''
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
        listen ${lan.nuc-home.lan}:18381;
        location / { return 404; }
        location = /health {
          allow 127.0.0.1; deny all;
          default_type application/json;
          alias /run/disk-fleet/report.json;
        }
        location ~ ^/api/(devices/register|collector/error|device/[0-9a-f-]+/smart)$ {
          limit_except POST { deny all; }
          ${lib.concatMapStringsSep "\n" (host: "allow ${lan.${host}.lan};") collectors}
          deny all;
          proxy_pass http://127.0.0.1:18080$uri;
        }
        ${lib.concatMapStringsSep "\n" (host: ''
          location = /${lan.${host}.installationId or host}.json {
            root /run/disk-ingest;
            allow ${lan.${host}.lan}; deny all;
            limit_except PUT { deny all; }
            client_max_body_size 64k;
            dav_methods PUT;
            dav_access user:rw group:r all:r;
          }
        '') collectors}
      }
    }
  '';
in
{
  imports = [
    { inherit (gatus) assertions systemd; }
    { inherit (dashboard) system systemd; }
    { inherit (disks) services systemd users; }
  ];
  services.homepage-dashboard = dashboard.services.homepage-dashboard // {
    inherit (homepage) package;
    openFirewall = false;
    allowedHosts = "localhost:${toString homepage.listenPort},homepage.cinnamon-rooster.ts.net";
  };
  networking.firewall.interfaces.${lan.nuc-home.ethernet}.allowedTCPPorts = [ 18381 ];
  # The compute runner can read the snapshot, never a shell or an SSH tunnel.
  users.users.emiller.openssh.authorizedKeys.keys = [
    ''from="${lan.nuc-compute.lan}",restrict,command="${pkgs.coreutils}/bin/cat /run/disk-fleet/report.json" ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAINySt3IydiKSrRoY/bp1dCC6pk4Pz4nbrMcLHXIfiNn6 nuc-compute disk report only''
  ];
  systemd.timers = lib.genAttrs timers (_: guarded);
  systemd.services = lib.mkMerge [
    (lib.genAttrs (
      timers
      ++ [
        "gatus"
        "gatus-email"
        "gatus-notion"
        "homepage-dashboard"
        "scrutiny"
        "influxdb2"
        "disk-ingest"
      ]
    ) (_: guarded))
    {
      # Require the stopped source's state, including both sides of the Influx
      # credentials. Never bootstrap fresh queues or keys on a partial restore.
      gatus.unitConfig.ConditionFileNotEmpty = "/var/lib/private/gatus/data.db";
      gatus-email.unitConfig.ConditionFileNotEmpty = "/var/lib/private/gatus-email/events.sqlite";
      gatus-notion.unitConfig.ConditionFileNotEmpty = "/var/lib/private/gatus-notion/incidents.sqlite";
      scrutiny.unitConfig.ConditionFileNotEmpty = [
        "/var/lib/private/scrutiny/influx.json"
        "/var/lib/private/scrutiny/scrutiny.db"
      ];
      influxdb2.unitConfig = {
        ConditionFileNotEmpty = [
          "/var/lib/influxdb2/influxd.bolt"
          "/var/lib/influxdb2/influxd.sqlite"
        ];
        ConditionDirectoryNotEmpty = "/var/lib/influxdb2/engine";
      };
      disk-ingest.serviceConfig.ExecStart = lib.mkForce "${pkgs.nginx}/bin/nginx -e stderr -p /run/disk-ingest/ -c ${ingest}";
      tailscale-gatus = proxy "gatus" "gatus" gatusPort "/health";
      tailscale-homepage = proxy "homepage" "homepage-dashboard" homepage.listenPort "/";
    }
  ];
}
