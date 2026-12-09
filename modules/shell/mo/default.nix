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
  cfg = config.modules.shell.mo;
  # Homebrew's entrypoint and its child scripts use Apple's Bash 3.2, which
  # stalls in the Application Support scan. Keep the keg untouched and re-exec
  # only Mole scripts under Nix's Bash, including commands launched by its menu.
  mole = pkgs.runCommand "mole-homebrew-bash" { nativeBuildInputs = [ pkgs.makeWrapper ]; } ''
    mkdir -p "$out/bin"
    makeWrapper /opt/homebrew/bin/mole "$out/bin/mole" \
      --set BASH_ENV ${../../../config/mole/bash-env.sh} \
      --set MOLE_BASH_BIN ${pkgs.bash}/bin/bash
    ln -s mole "$out/bin/mo"
  '';
  diskReport = pkgs.writeShellApplication {
    name = "mole-disk-report";
    runtimeInputs = [
      pkgs.coreutils
      pkgs.gnused
    ];
    text = ''
      export PATH="${mole}/bin:${config.user.home}/.local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin:$PATH"
      export MOLE_REPORT_AMP_SETTINGS=${../../../config/mole/report-amp-settings.json}
      export MOLE_REPORT_NOTIFY=1
      ${builtins.readFile ../../../config/mole/disk-reclaim-report.sh}
    '';
  };
  agentPrune = pkgs.writeShellApplication {
    name = "prune-agent-data";
    runtimeInputs = [
      pkgs.coreutils
      pkgs.git
    ];
    text = builtins.readFile ../../../config/mole/prune-agent-data.sh;
  };
  cachePrune = pkgs.writeShellApplication {
    name = "prune-tool-caches";
    runtimeInputs = [ pkgs.coreutils ];
    text = ''
      # launchd's PATH lacks Homebrew, mise, uv and OrbStack.
      export PATH="${config.user.home}/.local/bin:/opt/homebrew/bin:/etc/profiles/per-user/${config.user.name}/bin:/run/current-system/sw/bin:/usr/local/bin:$PATH"
      ${builtins.readFile ../../../config/mole/prune-tool-caches.sh}
    '';
  };
in
{
  options.modules.shell.mo = with types; {
    enable = mkBoolOpt false;
    diskReport.enable = mkBoolOpt false;
    # Weekly removal of agent scratch, job output, evidence and clean worktrees
    # untouched for 30 days. AGENT_PRUNE_DRY_RUN=1 prune-agent-data previews it.
    agentPrune.enable = mkBoolOpt false;
    # Weekly uv, Homebrew, pnpm, npm, bun, mise and Docker cache prune.
    # CACHE_PRUNE_DRY_RUN=1 prune-tool-caches previews it.
    cachePrune.enable = mkBoolOpt false;
    purgePaths = mkOpt' (listOf str) [ ] ''
      Project scan directories for `mo purge`, written to
      $XDG_CONFIG_HOME/mole/purge_paths (one path per line).

      This file is Nix-managed (a read-only store symlink), so edit this
      option and rebuild rather than running `mo purge --paths`.
    '';
  };

  config = mkIf cfg.enable (
    mkMerge (
      [
        {
          home.configFile = mkIf (cfg.purgePaths != [ ]) {
            "mole/purge_paths".text = concatMapStringsSep "\n" (p: p) cfg.purgePaths + "\n";
          };
        }
      ]
      ++ optionals isDarwin [
        {
          # Own Mole here, using Homebrew core rather than the legacy tw93 tap.
          # Hosts disable activation-time upgrades; update explicitly with hey mole-upgrade.
          homebrew.brews = [ "homebrew/core/mole" ];
          environment.systemPackages = [ mole ];
          user.packages =
            optionals cfg.diskReport.enable [ diskReport ]
            ++ optionals cfg.agentPrune.enable [ agentPrune ]
            ++ optionals cfg.cachePrune.enable [ cachePrune ];
          launchd.user.agents =
            optionalAttrs cfg.cachePrune.enable {
              prune-tool-caches = {
                command = "${cachePrune}/bin/prune-tool-caches";
                serviceConfig = {
                  # Sunday, before the agent prune and the disk report.
                  StartCalendarInterval = {
                    Weekday = 0;
                    Hour = 8;
                    Minute = 0;
                  };
                  ProcessType = "Background";
                  LowPriorityIO = true;
                  StandardOutPath = "${config.user.home}/Library/Logs/prune-tool-caches.log";
                  StandardErrorPath = "${config.user.home}/Library/Logs/prune-tool-caches.err.log";
                  EnvironmentVariables.HOME = config.user.home;
                  # pnpm writes a temp file in the working directory; launchd's is /.
                  WorkingDirectory = config.user.home;
                };
              };
            }
            // optionalAttrs cfg.agentPrune.enable {
              prune-agent-data = {
                command = "${agentPrune}/bin/prune-agent-data";
                serviceConfig = {
                  # Sunday, before the disk report, so the report shows what is left.
                  StartCalendarInterval = {
                    Weekday = 0;
                    Hour = 8;
                    Minute = 30;
                  };
                  ProcessType = "Background";
                  LowPriorityIO = true;
                  StandardOutPath = "${config.user.home}/Library/Logs/prune-agent-data.log";
                  StandardErrorPath = "${config.user.home}/Library/Logs/prune-agent-data.err.log";
                  EnvironmentVariables.HOME = config.user.home;
                };
              };
            }
            // optionalAttrs cfg.diskReport.enable {
              mole-disk-report = {
                command = "${diskReport}/bin/mole-disk-report";
                serviceConfig = {
                  # Sunday morning in the host's local timezone. No cleanup.
                  StartCalendarInterval = {
                    Weekday = 0;
                    Hour = 9;
                    Minute = 0;
                  };
                  ProcessType = "Background";
                  LowPriorityIO = true;
                  StandardOutPath = "${config.user.home}/Library/Logs/mole-disk-report.log";
                  StandardErrorPath = "${config.user.home}/Library/Logs/mole-disk-report.err.log";
                  EnvironmentVariables.HOME = config.user.home;
                  WorkingDirectory = config.user.home;
                };
              };
            };
        }
      ]
    )
  );
}
