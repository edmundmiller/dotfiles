{
  config,
  lib,
  pkgs,
  ...
}:
let
  host = config.networking.hostName;
  nas = host == "unas";
  lan = builtins.fromJSON (builtins.readFile ../../home-network.json);
  # Keep collector identities independent of the fleet server.
  collectorId = lan.${host}.installationId or host;
  fleet = host == "nuc-home";
  # Ingest checks the collector's LAN source address, including on the hub.
  endpoint = "http://${lan.nuc-home.lan}:18381";
  packages = import ./scrutiny-packages.nix { inherit pkgs; };
  pingFile = ./heartbeats + "/${host}/disk-health-ping-url.age";
in
{
  age.secrets = lib.optionalAttrs (builtins.pathExists pingFile) {
    disk-health-ping-url = {
      file = pingFile;
      owner = "root";
      mode = "0400";
    };
  };

  services.scrutiny.collector = {
    enable = true;
    package = packages.collector;
    schedule = "*:0/15";
    settings = {
      host.id = collectorId;
      api.endpoint = endpoint;
    }
    // lib.optionalAttrs nas {
      # Extended ATA log 0x0c times out through the UNAS HBA on the legacy WD60EFAX.
      commands.metrics_info_args = "--info --json -n standby";
      commands.metrics_smart_args = "--all --json -n standby";
    };
  };
  systemd.services.scrutiny-collector = {
    serviceConfig.TimeoutStartSec = "3min";
    postStart = "touch /run/disk-collector-success";
    # Scan the HDDs only once an hour, without relying on the kernel's sdX order.
    preStart = lib.mkAfter (
      lib.optionalString nas ''
        if [ "$(date +%M)" -ge 15 ]; then
          file=/run/scrutiny-collector/config.yaml
          ${pkgs.jq}/bin/jq '.allow_listed_devices = ["/dev/nvme0"]' "$file" > "$file.tmp"
          mv "$file.tmp" "$file"
        fi
      ''
    );
  };

  services.smartd = {
    enable = true;
    defaults.autodetected = "-a -n standby,q -s (S/../../3/02|L/../01/./03)";
  };
  systemd.services.smartd.serviceConfig.LogsDirectory = "smartd";
  # Stagger long tests across the mirror, preservation and legacy disks.
  services.smartd.devices = lib.optionals nas (
    lib.imap0
      (index: id: {
        device = "/dev/disk/by-id/ata-WDC_${id}";
        options = "-d sat -d removable -a -n standby,q -s (S/../../${toString (index + 3)}/02|L/../${toString (10 + index * 4)}/./03)";
      })
      [
        "WD160EDGZ-11B2DA0_2PHTEHKT"
        "WD160EDGZ-11B2DA0_3HGZMWEN"
        "WD180EDGZ-11B2DA0_3FH06MJT"
        "WD60EFAX-68SHWN0_WD-WX21D39DZLK1"
      ]
  );

  systemd.timers.disk-evidence = {
    wantedBy = [ "timers.target" ];
    timerConfig = {
      OnCalendar = "*:0/5";
      AccuracySec = "10s";
      Persistent = true;
    };
  };
  systemd.timers.disk-heartbeat = {
    wantedBy = [ "timers.target" ];
    timerConfig = {
      OnCalendar = "*:1/5:30";
      AccuracySec = "10s";
    };
  };
  systemd.services.disk-heartbeat = {
    serviceConfig = {
      Type = "oneshot";
      RuntimeDirectory = "disk-heartbeat";
      RuntimeDirectoryPreserve = "yes";
      ProtectSystem = "strict";
      ProtectHome = true;
      PrivateDevices = true;
      NoNewPrivileges = true;
      TimeoutStartSec = "30s";
    };
    script = ''
      healthy=true
      report=${if fleet then "/run/disk-fleet/report.json" else "/run/disk-evidence/latest.json"}
      if ! ${pkgs.jq}/bin/jq -e '((now - .timestamp) | . >= -60 and . <= 720) and
        ${if fleet then ".healthy == true" else ".issues == []"}' "$report" >/dev/null ||
        ! test -f /run/disk-collector-success ||
        (( $(date +%s) - $(stat -c %Y /run/disk-collector-success) > 2100 )); then
        healthy=false
      fi
      cd /run/disk-heartbeat
      printf '{"healthy":%s}\n' "$healthy" > health.tmp
      mv health.tmp health.json
      if ! test -s /run/agenix/disk-health-ping-url; then
        echo 'No disk Healthchecks URL provisioned' >&2
        exit 0
      fi
      url=$(cat /run/agenix/disk-health-ping-url)
      [[ "$url" =~ ^https://hc-ping\.com/[a-z0-9-]+$ ]] || exit 1
      if [ "$healthy" = false ]; then url="$url/fail"; fi
      printf 'url = "%s"\n' "$url" | ${pkgs.curl}/bin/curl -q -fs --max-time 15 --config - -o /dev/null
    '';
  };
  systemd.services.disk-evidence = {
    environment.DISK_COLLECTOR_ID = collectorId;
    wants = [ "network-online.target" ];
    after = [
      "smartd.service"
      "network-online.target"
      "disk-ingest.service"
    ];
    path = [
      pkgs.util-linux
      pkgs.systemd
    ]
    ++ (if host == "nuc" then [ config.boot.zfs.package ] else [ pkgs.btrfs-progs ]);
    serviceConfig = {
      Type = "oneshot";
      TimeoutStartSec = "2min";
      RuntimeDirectory = "disk-evidence";
      RuntimeDirectoryPreserve = "yes";
    };
    script = ''
      ${pkgs.python3}/bin/python3 -I ${./evidence.py} > /run/disk-evidence/latest.tmp
      mv /run/disk-evidence/latest.{tmp,json}
      ${pkgs.curl}/bin/curl -fsS --max-time 10 --upload-file /run/disk-evidence/latest.json \
        ${lib.escapeShellArg "${endpoint}/${collectorId}.json"}
    '';
  };
}
