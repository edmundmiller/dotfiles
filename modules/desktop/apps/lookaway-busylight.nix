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
  cfg = config.modules.desktop.apps.lookawayBusylight;
  # shortcut: python 3.14 aborts on `import ctypes` (libffi trampoline) on macOS 27; drop the pin once python3 works.
  busylightPython = pkgs.python313.withPackages (ps: [ ps.busylight-for-humans ]);
in
{
  options.modules.desktop.apps.lookawayBusylight = {
    enable = mkBoolOpt false;
    # busylight-status.py status after a meeting; "offline" lights it only during meetings.
    meetingEndStatus = mkOpt types.str "available";
  };

  # Mirror LookAway's meeting detection to the USB busylight (Luxafor Flag or
  # Kuando Busylight). LookAway's automations only cover break start/end, so
  # this tails its debug log for meeting pause/resume lines.
  config = optionalAttrs isDarwin (
    mkIf cfg.enable {
      launchd.user.agents.lookaway-busylight = {
        command = "${busylightPython}/bin/python ${config.dotfiles.binDir}/lookaway-busylight-monitor.py";
        serviceConfig = {
          RunAtLoad = true;
          KeepAlive = true;
          StandardOutPath = "/tmp/lookaway-busylight.log";
          StandardErrorPath = "/tmp/lookaway-busylight.err";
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
