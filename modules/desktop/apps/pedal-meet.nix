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
  cfg = config.modules.desktop.apps.pedalMeet;
in
{
  options.modules.desktop.apps.pedalMeet.enable = mkBoolOpt false;

  config = optionalAttrs isDarwin (
    mkIf cfg.enable {
      # pedal-meet owns F13, so Hex must not bind it too.
      modules.desktop.apps.hex.settings.second_dictation_hotkey = mkForce null;

      launchd.user.agents.pedal-meet.serviceConfig = {
        ProgramArguments = [
          (getExe pkgs.my.pedal-meet)
          "/run/current-system/sw/bin/hex"
        ];
        RunAtLoad = true;
        KeepAlive = true;
        ProcessType = "Interactive";
        StandardErrorPath = "${config.user.home}/Library/Logs/pedal-meet.log";
      };
    }
  );
}
