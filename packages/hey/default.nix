{
  pkgs,
  lib,
  mise,
  misePath ? lib.getExe mise,
  unstable,
}:

let
  candidate = import ../../prototypes/hey-blood {
    inherit pkgs misePath;
    inherit (unstable) rom;
  };
in
candidate
// {
  # Building the candidate already runs both isolated Blood suites. Also
  # exercise the installed entrypoints without invoking a host operation.
  tests = pkgs.runCommand "hey-native" { } ''
    export HOME="$TMPDIR"
    export HEY_FRESHNESS=0
    for family in task desktop macos prepare nuc snapshot; do
      test -x "${candidate}/libexec/hey/$family"
    done
    ${candidate}/bin/hey-task search --help | grep -F 'Usage: hey search'
    ${candidate}/bin/hey-task-prepare agents:prepare --help | grep -F -- '--workspace'
    ${candidate}/bin/agent-run --help >/dev/null
    touch "$out"
  '';
}
