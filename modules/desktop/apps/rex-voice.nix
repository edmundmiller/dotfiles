{
  config,
  lib,
  pkgs,
  isDarwin,
  ...
}:
with lib;
with lib.my;
{
  options.modules.desktop.apps.rexVoice.enable = mkBoolOpt false;

  config = optionalAttrs isDarwin (
    mkIf config.modules.desktop.apps.rexVoice.enable {
      home.file.".pi/agent/extensions/rex-voice.ts".source = ../../../packages/rex-voice/pi-voice.ts;
      launchd.user.agents.rex-voice.serviceConfig = {
        ProgramArguments = [
          "${pkgs.my.rex-voice}/Applications/Rex Voice.app/Contents/MacOS/RexVoice"
          "${pkgs.nodejs}/bin/node"
          "${pkgs.my.rex-voice}/share/rex-voice"
        ];
        EnvironmentVariables.PATH = "/etc/profiles/per-user/${config.user.name}/bin:/run/current-system/sw/bin:/usr/bin:/bin";
        RunAtLoad = true;
        KeepAlive.SuccessfulExit = false;
        ThrottleInterval = 15;
        StandardErrorPath = "${config.user.home}/Library/Logs/rex-voice.log";
      };
    }
  );
}
