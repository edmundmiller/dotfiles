{
  config,
  lib,
  isDarwin,
  ...
}:
with lib;
with lib.my;
let
  cfg = config.modules.desktop.macos.loadwatch;
in
{
  options.modules.desktop.macos.loadwatch = {
    enable = mkBoolOpt false;
    # load1 above this captures the top processes into the captures directory.
    spikeThreshold = mkOpt types.int 18;
  };

  # One CSV row per minute of load, idle CPU, top processes and wake age in
  # ~/.local/state/loadwatch, for diagnosing slowdowns after the fact.
  config = optionalAttrs isDarwin (
    mkIf cfg.enable {
      launchd.user.agents.loadwatch.serviceConfig = {
        # /bin/bash: the script relies on BSD tools and Apple's top/pmset.
        ProgramArguments = [
          "/bin/bash"
          "${../../../bin/loadwatch}"
        ];
        EnvironmentVariables.LOADWATCH_THRESH = toString cfg.spikeThreshold;
        RunAtLoad = true;
        KeepAlive = true;
        ProcessType = "Background";
        LowPriorityIO = true;
        Nice = 10;
        StandardOutPath = "/tmp/loadwatch.log";
        StandardErrorPath = "/tmp/loadwatch.err";
      };
    }
  );
}
