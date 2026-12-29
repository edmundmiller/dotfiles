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
  cfg = config.modules.desktop.apps.djiMicMiniReceiverMute;
  hex = config.modules.desktop.apps.hex;
in
{
  options.modules.desktop.apps.djiMicMiniReceiverMute.enable = mkBoolOpt false;

  config = optionalAttrs isDarwin (
    mkIf cfg.enable {
      home.file.".local/bin/dji-mic-mini-receiver-mute".source =
        lib.getExe pkgs.my.dji-mic-mini-receiver-mute;

      # Keep the same signing identity across upgrades so Input Monitoring survives.
      home-manager.users.${config.user.name} =
        { lib, ... }:
        {
          home.activation.hexRemote = lib.mkIf (hex.enable && hex.signingIdentity != null) (
            lib.hm.dag.entryAfter [ "copyApps" ] ''
              (
                set -e
                if [[ -v DRY_RUN ]]; then exit 0; fi
                app="$HOME/Applications/Hex Remote.app"
                source="${pkgs.my.hex-remote}/Applications/Hex Remote.app"
                marker=Contents/Resources/nix-source
                requirement=${lib.escapeShellArg ''identifier "dev.edmundmiller.hex-remote" and certificate leaf = H"${hex.signingIdentity}"''}
                if [ -L "$app" ] || { [ -e "$app" ] && [ ! -f "$app/$marker" ]; }; then
                  echo "Hex Remote: refusing to replace unmanaged $app" >&2
                  exit 1
                fi
                if /usr/bin/cmp -s "$source/$marker" "$app/$marker" &&
                    /usr/bin/codesign --verify --strict -R="$requirement" "$app"; then
                  exit 0
                fi
                /bin/mkdir -p "$HOME/Applications"
                stage=$(/usr/bin/mktemp -d "$HOME/Applications/.hex-remote.XXXXXX")
                trap 'if [ -d "$stage/previous.app" ] && [ ! -e "$app" ]; then /bin/mv "$stage/previous.app" "$app" || exit 1; fi; /bin/rm -rf "$stage"' EXIT
                /usr/bin/ditto "$source" "$stage/Hex Remote.app"
                /bin/chmod -R u+w "$stage/Hex Remote.app"
                /usr/bin/codesign --force --timestamp=none --sign ${lib.escapeShellArg hex.signingIdentity} "$stage/Hex Remote.app"
                /usr/bin/codesign --verify --strict -R="$requirement" "$stage/Hex Remote.app"
                if [ -e "$app" ]; then /bin/mv "$app" "$stage/previous.app"; fi
                /bin/mv "$stage/Hex Remote.app" "$app"
              )
            ''
          );
        };
    }
  );
}
