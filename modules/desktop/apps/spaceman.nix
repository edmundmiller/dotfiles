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
          # first so it restores parked windows, then reopen the managed copy.
          # A hand-installed copy would tile beside the managed one, so quit it
          # too and move it to the Trash.
          home.activation.spacemanQuitBeforeUpdate = lib.hm.dag.entryBefore [ "copyApps" ] ''
            spacemanReopen=
            spacemanQuit() {
              /usr/bin/pgrep -f -- "$1/Contents/MacOS/spaceman-agent" >/dev/null || return 0
              echo "Spaceman: pausing and quitting $1" >&2
              run "$1/Contents/MacOS/spaceman" ctl pause
              run "$1/Contents/MacOS/spaceman" ctl quit
              spacemanReopen=1
              [[ -v DRY_RUN ]] && return 0
              for _ in $(seq 1 60); do
                /usr/bin/pgrep -f -- "$1/Contents/MacOS/spaceman-agent" >/dev/null || return 0
                sleep 0.5
              done
              echo "Spaceman: $1 still running after 30 s; aborting before replacing it" >&2
              exit 1
            }
            spacemanApp=${lib.escapeShellArg app}
            if [[ -d "$spacemanApp" ]] \
              && ! { /usr/bin/cmp -s ${lib.escapeShellArg newApp}/Contents/MacOS/spaceman-agent "$spacemanApp/Contents/MacOS/spaceman-agent" \
                && /usr/bin/cmp -s ${lib.escapeShellArg newApp}/Contents/Info.plist "$spacemanApp/Contents/Info.plist"; }; then
              spacemanQuit "$spacemanApp"
            fi
            # Match the bundle ID: Homebrew's unrelated Spaceman.app is left alone.
            for spacemanStray in /Applications/Spaceman.app "$HOME/Applications/Spaceman.app"; do
              if [[ "$(/usr/bin/defaults read "$spacemanStray/Contents/Info" CFBundleIdentifier 2>/dev/null)" == anomaly.spaceman ]]; then
                spacemanQuit "$spacemanStray"
                echo "Spaceman: moving unmanaged $spacemanStray to the Trash" >&2
                run /bin/mv "$spacemanStray" "$HOME/.Trash/Spaceman-$(/bin/date +%Y%m%d%H%M%S).app"
              fi
            done
          '';
          home.activation.spacemanReopenAfterUpdate = lib.hm.dag.entryAfter [ "copyApps" ] ''
            if [[ -n "${"$"}{spacemanReopen:-}" ]]; then
              run /usr/bin/open -g ${lib.escapeShellArg app}
            fi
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
