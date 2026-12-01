{
  config,
  lib,
  pkgs,
  isDarwin,
  ...
}:
let
  cfg = config.modules.desktop.apps.spaceman;
  app = "${config.user.home}/Applications/Home Manager Apps/Spaceman.app";
  newApp = "${pkgs.my.spaceman}/Applications/Spaceman.app";
in
{
  options.modules.desktop.apps.spaceman.enable = lib.my.mkBoolOpt false;

  config = lib.optionalAttrs isDarwin (
    lib.mkIf cfg.enable {
      # Home Manager's copyApps installs a real, signed bundle at this path.
      home-manager.users.${config.user.name} =
        { lib, ... }:
        {
          home.packages = [ pkgs.my.spaceman ];
          # copyApps must not replace the bundle under a running agent: quit it
          # first so it restores parked windows, then reopen the new bundle.
          home.activation.spacemanQuitBeforeUpdate = lib.hm.dag.entryBefore [ "copyApps" ] ''
            spacemanReopen=
            spacemanApp=${lib.escapeShellArg app}
            if [[ -d "$spacemanApp" ]] \
              && /usr/bin/pgrep -f -- "$spacemanApp/Contents/MacOS/spaceman-agent" >/dev/null \
              && ! { /usr/bin/cmp -s ${lib.escapeShellArg newApp}/Contents/MacOS/spaceman-agent "$spacemanApp/Contents/MacOS/spaceman-agent" \
                && /usr/bin/cmp -s ${lib.escapeShellArg newApp}/Contents/Info.plist "$spacemanApp/Contents/Info.plist"; }; then
              echo "Spaceman: pausing and quitting before the app is replaced" >&2
              run "$spacemanApp/Contents/MacOS/spaceman" ctl pause
              run "$spacemanApp/Contents/MacOS/spaceman" ctl quit
              if [[ ! -v DRY_RUN ]]; then
                for _ in $(seq 1 60); do
                  /usr/bin/pgrep -f -- "$spacemanApp/Contents/MacOS/spaceman-agent" >/dev/null || break
                  sleep 0.5
                done
                if /usr/bin/pgrep -f -- "$spacemanApp/Contents/MacOS/spaceman-agent" >/dev/null; then
                  echo "Spaceman: still running after 30 s; aborting before copyApps replaces it" >&2
                  exit 1
                fi
              fi
              spacemanReopen=1
            fi
          '';
          home.activation.spacemanReopenAfterUpdate = lib.hm.dag.entryAfter [ "copyApps" ] ''
            if [[ -n "${"$"}{spacemanReopen:-}" ]]; then
              run /usr/bin/open -g ${lib.escapeShellArg app}
            fi
            # A hand-installed copy runs beside the managed one and both tile.
            # Match the bundle ID: Homebrew's unrelated Spaceman.app is fine.
            for spacemanStray in /Applications/Spaceman.app "$HOME/Applications/Spaceman.app"; do
              if [[ "$(/usr/bin/defaults read "$spacemanStray/Contents/Info" CFBundleIdentifier 2>/dev/null)" == anomaly.spaceman ]]; then
                spacemanState=installed
                /usr/bin/pgrep -f -- "$spacemanStray/Contents/MacOS/spaceman-agent" >/dev/null && spacemanState=running
                warnEcho "Spaceman: unmanaged copy $spacemanState at $spacemanStray; Nix manages ${app}. Run 'spaceman ctl pause' and 'spaceman ctl quit' against it, then delete it."
              fi
            done
          '';
        };
      # Do not enable the login-item reconciler on the work Mac: it deletes
      # unlisted login items. A one-shot open preserves existing startup apps.
      launchd.user.agents.spaceman.serviceConfig = {
        ProgramArguments = [
          "/usr/bin/open"
          "-g"
          app
        ];
        RunAtLoad = true;
      };
      home.file."Library/Application Support/Spaceman/config.toml".source =
        "${config.dotfiles.configDir}/spaceman/config.toml";
    }
  );
}
