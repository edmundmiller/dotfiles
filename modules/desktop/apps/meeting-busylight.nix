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
  cfg = config.modules.desktop.apps.meetingBusylight;
  # shortcut: python 3.14 aborts on `import ctypes` (libffi trampoline) on macOS 27; drop the pin once python3 works.
  busylightPython = pkgs.python313.withPackages (ps: [ ps.busylight-for-humans ]);
in
{
  options.modules.desktop.apps.meetingBusylight = {
    enable = mkBoolOpt false;
    # busylight-status.py status after a meeting; "offline" lights it only during meetings.
    meetingEndStatus = mkOpt types.str "available";
  };

  # Light the USB busylight (Luxafor Flag or Kuando Busylight) while any mic or camera is in use.
  config = optionalAttrs isDarwin (
    mkIf cfg.enable {
      launchd.user.agents.meeting-busylight = {
        command = "${busylightPython}/bin/python ${config.dotfiles.binDir}/meeting-busylight-monitor.py";
        serviceConfig = {
          RunAtLoad = true;
          KeepAlive = true;
          StandardOutPath = "/tmp/meeting-busylight.log";
          StandardErrorPath = "/tmp/meeting-busylight.err";
          EnvironmentVariables = {
            BUSYLIGHT_STATUS_SCRIPT = "${config.dotfiles.binDir}/busylight-status.py";
            BUSYLIGHT_PYTHON = "${busylightPython}/bin/python";
            BUSYLIGHT_MEETING_END_STATUS = cfg.meetingEndStatus;
          };
        };
      };
    }
  );
}
