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
  cfg = config.modules.agents.traces;
  package = pkgs.my.agent-traces;
  writeToken = "${config.user.home}/.local/share/agenix/agent-traces-r2-write-token";
  readToken = "${config.user.home}/.local/share/agenix/agent-traces-r2-read-token";
in
{
  options.modules.agents.traces = {
    enable = mkBoolOpt false;
    localArchive = mkBoolOpt false;
    hour = mkOpt types.int 3;
    minute = mkOpt types.int 30;
    catalogUri = mkOpt types.str "";
    warehouse = mkOpt types.str "";
  };

  config =
    optionalAttrs (!isDarwin) (
      mkIf cfg.localArchive {
        # A system timer, because a user timer without linger only runs during logins.
        systemd.services.agent-trace-archive = {
          description = "Archive local agent transcripts";
          startAt = "02:30";
          # The script exits 1 when a transcript changes mid-read. Retry later, since
          # a failed unit blocks guarded NUC repairs until the next nightly run.
          startLimitIntervalSec = 4 * 60 * 60;
          startLimitBurst = 5;
          serviceConfig = {
            Type = "oneshot";
            User = config.user.name;
            Restart = "on-failure";
            RestartSec = "10min";
            ExecStart = "${pkgs.python314}/bin/python3 -I ${./archive.py}";
            Nice = 19;
            IOSchedulingClass = "idle";
          };
        };
        systemd.timers.agent-trace-archive.timerConfig.Persistent = true;
      }
    )
    // optionalAttrs isDarwin (mkMerge [
      (mkIf cfg.localArchive {
        launchd.user.agents.agent-trace-archive = {
          command = "${pkgs.python314}/bin/python3 -I ${./archive.py}";
          serviceConfig = {
            StartCalendarInterval = {
              Hour = 2;
              Minute = 30;
            };
            RunAtLoad = true;
            ProcessType = "Background";
            LowPriorityIO = true;
            StandardOutPath = "${config.user.home}/Library/Logs/agent-trace-archive.log";
            StandardErrorPath = "${config.user.home}/Library/Logs/agent-trace-archive.err.log";
          };
        };
      })
      (mkIf cfg.enable {
        assertions = [
          {
            assertion = cfg.catalogUri != "" && cfg.warehouse != "";
            message = "modules.agents.traces requires catalogUri and warehouse";
          }
        ];

        user.packages = [ package ];

        home-manager.users.${config.user.name} = {
          home.file.".local/share/agent-traces/explore.py".source = package.passthru.notebook;
        };

        launchd.user.agents.agent-traces = {
          command = "${package}/bin/python -m agent_traces.ingest";
          serviceConfig = {
            StartCalendarInterval = {
              Hour = cfg.hour;
              Minute = cfg.minute;
            };
            StandardOutPath = "${config.user.home}/Library/Logs/agent-traces.log";
            StandardErrorPath = "${config.user.home}/Library/Logs/agent-traces.err.log";
            EnvironmentVariables = {
              HOME = config.user.home;
              PATH = "/etc/profiles/per-user/${config.user.name}/bin:/run/current-system/sw/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin";
              PYTHONUNBUFFERED = "1";
              AGENT_TRACES_CATALOG_URI = cfg.catalogUri;
              AGENT_TRACES_WAREHOUSE = cfg.warehouse;
              AGENT_TRACES_WRITE_TOKEN_FILE = writeToken;
              AGENT_TRACES_READ_TOKEN_FILE = readToken;
            };
          };
        };
      })
    ]);
}
