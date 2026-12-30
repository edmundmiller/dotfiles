{ lib, pkgs, ... }:
let
  home = "/home/emiller";
  guards = {
    ConditionPathExists = "/var/lib/nuc-cutover/user-household-live";
    RequiresMountsFor = [ home ];
    ConditionPathIsMountPoint = "/home";
  };
  # PID 1 can check the root-only cutover directory. Run payloads as the
  # original user without requiring a login or a lingering user manager.
  householdService = {
    wantedBy = [ "multi-user.target" ];
    after = [ "network-online.target" ];
    wants = [ "network-online.target" ];
    unitConfig = guards;
    environment.HOME = home;
    serviceConfig = {
      User = "emiller";
      WorkingDirectory = home;
      Restart = "always";
      RestartSec = 5;
    };
  };
  adapter = "${home}/.local/bin/betty-lift-booking-adapter.mjs";
  bookingToken = "${home}/.local/share/mill-docs-agents/lift-booking-adapter-token";
  bookingEnv = "/var/lib/hermes-betty/.hermes/.env";
  bookingScript = "${home}/src/personal/agents-workspace/agents/betty/skills/lifetime-class-booking/scripts/lifetime_book.py";
  bookingPython = pkgs.python3.withPackages (ps: [ ps.requests ]);
  tv = "${home}/src/tvswitch";
  tvPython = pkgs.python3.withPackages (ps: [ ps.websockets ]);
  capture = "${home}/.local/state/ecobee-capture";
  capturePython = pkgs.python3.withPackages (ps: [
    ps.beautifulsoup4
    ps.dnspython
  ]);
  observer = "${home}/.local/share/meshify-standby-observer";
in
{
  networking.firewall.interfaces.eno1.allowedTCPPorts = [ 8766 ];

  systemd.services = {
    betty-lift-booking-adapter = lib.recursiveUpdate householdService {
      description = "Betty Lift booking adapter";
      unitConfig.ConditionFileNotEmpty = [
        adapter
        bookingToken
        bookingEnv
        bookingScript
      ];
      environment = {
        BETTY_LIFT_ADAPTER_PORT = "8792";
        BETTY_LIFT_ADAPTER_TOKEN_FILE = bookingToken;
        BETTY_LIFT_ENV_FILE = bookingEnv;
        BETTY_LIFT_SCRIPT = bookingScript;
        BETTY_LIFT_PYTHON = "${bookingPython}/bin/python3";
      };
      serviceConfig.ExecStart = "${pkgs.nodejs}/bin/node ${adapter}";
    };

    tvswitch = lib.recursiveUpdate householdService {
      description = "TV input switcher (LG B4 over SSAP)";
      unitConfig.ConditionFileNotEmpty = [
        "${tv}/tvswitch.py"
        "${tv}/lgtv.py"
        "${tv}/targets.json"
      ];
      serviceConfig = {
        ExecStart = "${tvPython}/bin/python3 ${tv}/tvswitch.py";
        Restart = "on-failure";
        UMask = "0077";
      };
    };

    ecobee-capture = lib.recursiveUpdate householdService {
      description = "Private Ecobee connectivity and HomeKit capture";
      after = householdService.after ++ [ "home-assistant.service" ];
      unitConfig.ConditionPathExists = [
        guards.ConditionPathExists
        "/var/lib/nuc-cutover/home-live"
        "/var/lib/nuc-cutover/ecobee-capture-live"
      ];
      unitConfig.ConditionFileNotEmpty = [
        "${capture}/capture.py"
        "/run/agenix/ha-service-token"
      ];
      environment.PATH = lib.mkForce "/run/current-system/sw/bin:/run/wrappers/bin";
      serviceConfig = {
        WorkingDirectory = capture;
        UMask = "0077";
        ExecStart = "${capturePython}/bin/python3 capture.py";
        ExecStopPost = "${capturePython}/bin/python3 capture.py off";
        RestartSec = 10;
        TimeoutStopSec = 55;
        LimitCORE = 0;
        StandardOutput = "null";
        StandardError = "null";
      };
    };

    meshify-standby-observer = {
      description = "Observe Meshify standby independently of Home Assistant";
      unitConfig = guards // {
        ConditionFileNotEmpty = [
          "${observer}/meshify-standby-observer"
          "${observer}/meshify-play-known-hosts"
          "${home}/.ssh/meshify_play_ed25519"
          "${home}/.config/meshify-standby-observer/alert.json"
        ];
      };
      environment.HOME = home;
      path = [ pkgs.openssh ];
      serviceConfig = {
        Type = "oneshot";
        User = "emiller";
        WorkingDirectory = home;
        ExecStart = "${pkgs.python3}/bin/python3 ${observer}/meshify-standby-observer sample --json";
        UMask = "0077";
        TimeoutStartSec = 50;
        NoNewPrivileges = true;
        PrivateTmp = true;
        StandardOutput = "null";
      };
    };
  };

  systemd.timers.meshify-standby-observer = {
    description = "Sample Meshify standby every five minutes";
    wantedBy = [ "timers.target" ];
    unitConfig = guards;
    timerConfig = {
      OnCalendar = "*-*-* *:00/5:00";
      OnStartupSec = "30s";
      AccuracySec = "1s";
      Persistent = false;
    };
  };
}
