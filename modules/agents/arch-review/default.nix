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
  cfg = config.modules.agents.archReview;
  # Weekly headless Pi architecture review. Reports land in
  # ~/.local/state/arch-review/<date>/; proposals become `architecture` beads.
  # Rerun filing only with `arch-review --file-only --date YYYY-MM-DD`.
  package = pkgs.writeShellApplication {
    name = "arch-review";
    runtimeInputs = [
      pkgs.git
      pkgs.librsvg
    ];
    text = ''
      export ARCH_REVIEW_PROMPT=${./prompt.md}
      exec ${pkgs.python3}/bin/python3 -I ${./arch_review.py} "$@"
    '';
  };
in
{
  options.modules.agents.archReview = {
    enable = mkBoolOpt false;
    weekday = mkOpt types.int 1;
    hour = mkOpt types.int 8;
    minute = mkOpt types.int 0;
  };

  config = optionalAttrs isDarwin (
    mkIf cfg.enable {
      user.packages = [ package ];

      launchd.user.agents.arch-review = {
        command = "${package}/bin/arch-review";
        serviceConfig = {
          StartCalendarInterval = {
            Weekday = cfg.weekday;
            Hour = cfg.hour;
            Minute = cfg.minute;
          };
          ProcessType = "Background";
          StandardOutPath = "${config.user.home}/Library/Logs/arch-review.log";
          StandardErrorPath = "${config.user.home}/Library/Logs/arch-review.err.log";
          WorkingDirectory = config.user.home;
          EnvironmentVariables = {
            HOME = config.user.home;
            # pi and br come from the user profile; git and rsvg-convert from the wrapper.
            PATH = "/etc/profiles/per-user/${config.user.name}/bin:/run/current-system/sw/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin";
            PYTHONUNBUFFERED = "1";
          };
        };
      };
    }
  );
}
