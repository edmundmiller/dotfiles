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
  cfg = config.modules.desktop.apps.streamdeckNeo;
  # Nix Python 3.14's libffi aborts on macOS 27 when hidapi opens; 3.13 works.
  # nixpkgs only pins the hidapi path on Linux, so pin it for Darwin too.
  streamdeck = pkgs.python313Packages.streamdeck.overridePythonAttrs (old: {
    postPatch = (old.postPatch or "") + ''
      substituteInPlace src/StreamDeck/Transport/LibUSBHIDAPI.py \
        --replace-fail '"Darwin": ["libhidapi.dylib"]' '"Darwin": ["${pkgs.hidapi}/lib/libhidapi.dylib"]'
    '';
  });
  python = pkgs.python313.withPackages (ps: [
    streamdeck
    ps.pillow
  ]);
  busylightPython = pkgs.python313.withPackages (ps: [ ps.busylight-for-humans ]);
in
{
  options.modules.desktop.apps.streamdeckNeo.enable = mkBoolOpt false;

  config = optionalAttrs isDarwin (
    mkIf cfg.enable {
      # Drives the deck without Elgato's app. Opening it succeeded with Stream Deck.app
      # running, but both may draw to it; quit that app (and its login item) for a clean deck.
      launchd.user.agents.streamdeck-neo.serviceConfig = {
        ProgramArguments = [
          "${python}/bin/python3"
          "${config.dotfiles.configDir}/streamdeck/neo.py"
        ];
        RunAtLoad = true;
        KeepAlive = true;
        ProcessType = "Interactive";
        EnvironmentVariables = {
          PATH = "/etc/profiles/per-user/${config.user.name}/bin:/run/current-system/sw/bin:/usr/bin:/bin";
          STREAMDECK_BUSYLIGHT = "${busylightPython}/bin/python ${config.dotfiles.binDir}/busylight-status.py";
        };
        StandardOutPath = "${config.user.home}/Library/Logs/streamdeck-neo.log";
        StandardErrorPath = "${config.user.home}/Library/Logs/streamdeck-neo.err.log";
      };
    }
  );
}
