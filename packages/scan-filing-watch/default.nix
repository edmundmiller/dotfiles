# launchd entry for family-ops' tools/scan-filing watcher. See src/app.blood.
{ pkgs, runCommand }:
let
  inherit (import ../../prototypes/hey-blood { inherit pkgs; }) blood;
in
runCommand "scan-filing-watch" { nativeBuildInputs = [ blood ]; } ''
  export HOME="$TMPDIR"
  mkdir -p src "$out/bin"
  cp ${./package.blood} package.blood
  cp ${./src/app.blood} src/app.blood
  blood build app.main -o "$out/bin/scan-filing-watch"
''
