# Imported explicitly by default.nix; exclude it from recursive module discovery.
{
  config,
  lib,
  pkgs,
  isDarwin,
  ...
}:
let
  cfg = config.modules.services.hass.healthcheck;
  readyFile = "/var/lib/hass-health/nuc-ha-runtime-gatus.ready";
  statusFile = "/run/hass-health/status.json";
  statusPort = 8124;
  # Dynamic users cannot traverse the root-only cutover directory.
  handoff = "-/var/lib/nuc-cutover/home-moved:/run/hass-home-moved";
  healthCommand = pkgs.writeShellScriptBin "hass-health" ''
    export HASS_EXPECTED_VERSION="''${HASS_EXPECTED_VERSION-${config.services.home-assistant.package.version}}"
    export HASS_CRITICAL_ENTITIES="''${HASS_CRITICAL_ENTITIES-climate.main_floor climate.master_suite script.goodnight script.good_morning script.get_ready_for_bed}"
    exec ${pkgs.python3.withPackages (ps: [ ps.websockets ])}/bin/python3 ${./hass-health.py} "$@"
  '';
in
{
  options.modules.services.hass.healthcheck = {
    enable = lib.my.mkBoolOpt false;
    tokenFile = lib.my.mkOpt lib.types.str "";
    expectedWarnings = lib.my.mkOpt (lib.types.listOf lib.types.str) [ ];
    # Integration domains whose devices may be switched off.
    expectedOffline = lib.my.mkOpt (lib.types.listOf lib.types.str) [ ];
  }
  // lib.my.mkRegistry {
    gatus = {
      name = "Home Assistant Runtime";
      group = "Smart Home";
      order = 15;
      url = "http://127.0.0.1:${toString statusPort}/health";
      interval = "60s";
      conditions = [ "[STATUS] == 200" ];
      alerts = true;
    };
  };

  config = lib.optionalAttrs (!isDarwin) (
    lib.mkIf config.modules.services.hass.enable {
      environment.systemPackages = [ healthCommand ];

      assertions = [
        {
          assertion = !cfg.enable || (cfg.tokenFile != "" && config.modules.services.gatus.enable);
          message = "HA health monitoring requires tokenFile and Gatus.";
        }
      ];

      systemd.services.hass-health = lib.mkIf cfg.enable {
        description = "Inspect HA runtime health for Gatus";
        after = [ "network-online.target" ];
        wants = [ "network-online.target" ];
        unitConfig.ConditionPathExists = readyFile;
        serviceConfig = {
          Type = "oneshot";
          DynamicUser = true;
          LoadCredential = [ "ha-token:${cfg.tokenFile}" ];
          BindReadOnlyPaths = [ handoff ];
          RuntimeDirectory = "hass-health";
          RuntimeDirectoryMode = "0755";
          RuntimeDirectoryPreserve = "yes";
          TimeoutStartSec = "90s";
          TimeoutStopSec = "10s";
          # 1 is unhealthy and 2 is unknown. Both are results, not a broken unit;
          # a failed unit here would fail any NixOS switch it overlaps.
          SuccessExitStatus = "1 2";
          NoNewPrivileges = true;
          ProtectSystem = "strict";
          ProtectHome = true;
          PrivateTmp = true;
          ExecStart = pkgs.writeShellScript "hass-health-check" ''
            # The original NUC still needs local reports for rollout comparisons.
            url='http://[::1]:8123'
            if test -f /run/hass-home-moved; then
              url=https://homeassistant.cinnamon-rooster.ts.net
            fi
            exec ${healthCommand}/bin/hass-health health --json \
              --url "$url" \
              --token-file "$CREDENTIALS_DIRECTORY/ha-token" \
              --climate-capture-request /run/hass-health/climate-capture.json \
              ${lib.escapeShellArgs (
                lib.concatMap (warning: [
                  "--expected-warning"
                  warning
                ]) cfg.expectedWarnings
                ++ lib.concatMap (domain: [
                  "--expected-offline"
                  domain
                ]) cfg.expectedOffline
              )}
          '';
          # Capture timeout/signal failures too, without publishing HA contents.
          ExecStopPost = "${pkgs.python3}/bin/python3 ${./monitor-gatus.py} publish --status-file ${statusFile}";
        };
      };

      # This path-triggered unit is independent of checker success and timeout.
      # An unhealthy health service must still publish to Gatus immediately.
      systemd.paths.hass-climate-capture = lib.mkIf cfg.enable {
        description = "Capture sampled master-suite unavailability without an agent";
        wantedBy = [ "multi-user.target" ];
        unitConfig.ConditionPathExists = readyFile;
        pathConfig.PathChanged = "/run/hass-health/climate-capture.json";
      };

      systemd.services.hass-climate-capture = lib.mkIf cfg.enable {
        description = "Record bounded privacy-filtered cached HomeKit diagnostics";
        path = [
          pkgs.systemd
          pkgs.iproute2
        ];
        serviceConfig = {
          Type = "oneshot";
          DynamicUser = true;
          LoadCredential = [ "ha-token:${cfg.tokenFile}" ];
          StateDirectory = "hass-climate-capture";
          StateDirectoryMode = "0700";
          BindReadOnlyPaths = [ "/run/hass-health:/run/hass-health-request" ];
          TimeoutStartSec = "75s";
          TimeoutStopSec = "5s";
          UMask = "0077";
          NoNewPrivileges = true;
          ProtectSystem = "strict";
          ProtectHome = true;
          PrivateTmp = true;
          RestrictAddressFamilies = [
            "AF_UNIX"
            "AF_INET"
            "AF_INET6"
            "AF_NETLINK"
          ];
          IPAddressDeny = "any";
          IPAddressAllow = "localhost";
          ExecStart = pkgs.writeShellScript "hass-climate-capture" ''
            exec ${pkgs.python3.withPackages (ps: [ ps.websockets ])}/bin/python3 \
              ${./climate-entity-diagnostics.py} \
              --automatic-request /run/hass-health-request/climate-capture.json \
              --state-directory "$STATE_DIRECTORY" \
              --token-file "$CREDENTIALS_DIRECTORY/ha-token"
          '';
        };
      };

      systemd.services.hass-health-http = lib.mkIf cfg.enable {
        description = "Serve freshness-aware HA status to local Gatus";
        # The first timer run creates the private runtime directory. Do not
        # start the reader before that directory exists or bypass boot grace.
        wantedBy = [ "hass-health.service" ];
        after = [ "hass-health.service" ];
        unitConfig.ConditionPathExists = readyFile;
        serviceConfig = {
          DynamicUser = true;
          NoNewPrivileges = true;
          ProtectSystem = "strict";
          ProtectHome = true;
          PrivateTmp = true;
          # DynamicUser + preserved RuntimeDirectory lives below /run/private.
          # Expose only this credential-free directory at a readable mountpoint.
          BindReadOnlyPaths = [
            "/run/hass-health:/run/hass-health-status"
            handoff
          ];
          # Recover the reader, never HA; a healthy file still expires normally.
          Restart = "on-failure";
          RestartSec = "5s";
          ExecStart = "${pkgs.python3}/bin/python3 ${./monitor-gatus.py} serve --status-file /run/hass-health-status/status.json --port ${toString statusPort}";
        };
      };

      systemd.timers.hass-health = lib.mkIf cfg.enable {
        description = "Inspect HA runtime health every two minutes";
        wantedBy = [ "timers.target" ];
        # Ordinary deployments must not arm the monitor before approved setup.
        unitConfig.ConditionPathExists = [ readyFile ];
        timerConfig = {
          # Let integrations finish their startup retries after a host boot.
          OnBootSec = "12min";
          OnUnitActiveSec = "2min";
          RandomizedDelaySec = "10s";
          AccuracySec = "10s";
        };
      };
    }
  );
}
