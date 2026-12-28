# System Settings → General → Login Items, as an allowlist.
# Enable with: modules.desktop.macos.loginItems.apps = [ "/Applications/Raycast.app" ];
#
# macOS keeps Login Items in a private database that only System Events can
# change, so Home Manager activation reconciles it: unlisted items are removed,
# listed apps that are installed but missing are added. `hey login-items`
# shows the drift without changing anything.
{
  config,
  lib,
  isDarwin,
  ...
}:
with lib;
with lib.my;
let
  cfg = config.modules.desktop.macos.loginItems;
in
{
  options.modules.desktop.macos.loginItems = {
    enable = mkBoolOpt false;
    # Absolute .app paths. Apps not installed yet are skipped until the next `hey re`.
    apps = mkOpt (types.listOf types.str) [ ];
  };

  config = optionalAttrs isDarwin (
    mkIf cfg.enable {
      home.configFile."login-items/apps.json".text = builtins.toJSON cfg.apps;

      home-manager.users.${config.user.name} =
        { lib, ... }:
        {
          # After Homebrew and Hex signing so freshly installed apps can be added.
          home.activation.loginItems =
            lib.hm.dag.entryAfter
              [
                "linkGeneration"
                "copyApps"
                "hexSigning"
              ]
              ''
                if [[ -v DRY_RUN ]]; then
                  echo "Login Items: would reconcile against ~/.config/login-items/apps.json"
                elif /bin/launchctl print "gui/$UID" >/dev/null 2>&1; then
                  # A stubborn app must not fail activation; the script names it.
                  /bin/bash ${../../../bin/hey.d/login-items} --apply || true
                else
                  echo "Skipping login items: no GUI session. Run hey re after logging in." >&2
                fi
              '';
        };
    }
  );
}
