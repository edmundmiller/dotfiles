# Pure Nix/build test: the weekly architecture review runs only on Seqeratop,
# Mondays at 08:00, through the packaged runner.
{
  macTraitorConfig,
  seqeratopConfig,
  pkgs,
}:
let
  inherit (builtins) filter length;
  inherit (pkgs.lib.strings) hasInfix;

  mac = macTraitorConfig.config;
  seqeratop = seqeratopConfig.config;
  agent = seqeratop.launchd.user.agents.arch-review or null;
  service = agent.serviceConfig;
  logs = "${seqeratop.user.home}/Library/Logs";

  assertions = [
    {
      test = seqeratop.modules.agents.archReview.enable && agent != null;
      msg = "Seqeratop must enable the weekly architecture review agent";
    }
    {
      test = !mac.modules.agents.archReview.enable && !(mac.launchd.user.agents ? arch-review);
      msg = "MacTraitor-Pro must not run the architecture review agent";
    }
    {
      test = hasInfix "/bin/arch-review" agent.command;
      msg = "The agent must run the packaged arch-review runner";
    }
    {
      test =
        {
          inherit (service.StartCalendarInterval) Weekday Hour Minute;
        } == {
          Weekday = 1;
          Hour = 8;
          Minute = 0;
        };
      msg = "The architecture review must run Mondays at 08:00 local time";
    }
    {
      test = service.RunAtLoad or false != true;
      msg = "The architecture review must not run on login or activation";
    }
    {
      test = service.StandardOutPath == "${logs}/arch-review.log";
      msg = "The architecture review must log stdout to ~/Library/Logs";
    }
    {
      test = service.StandardErrorPath == "${logs}/arch-review.err.log";
      msg = "The architecture review must log stderr to ~/Library/Logs";
    }
    {
      test = hasInfix "/etc/profiles/per-user/" service.EnvironmentVariables.PATH;
      msg = "The architecture review must find pi and br in the user profile";
    }
  ];

  failures = filter (assertion: !assertion.test) assertions;
in
pkgs.runCommand "arch-review-darwin-assertions"
  {
    passthru = { inherit assertions failures; };
  }
  ''
    if [ ${toString (length failures)} -ne 0 ]; then
      printf '%s\n' ${pkgs.lib.escapeShellArgs (map (failure: failure.msg) failures)} >&2
      exit 1
    fi
    mkdir -p "$out"
    echo "All architecture review Darwin assertions passed." > "$out/result"
  ''
