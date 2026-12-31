{ pkgs, runCommand }:
let
  inherit (import ../../prototypes/hey-blood { inherit pkgs; }) blood;
in
runCommand "app-audit" { nativeBuildInputs = [ blood ]; } ''
  export HOME="$TMPDIR"
  cp ${./package.blood} package.blood
  cp ${./audit.blood} audit.blood
  cp ${./audit_tests.blood} audit_tests.blood
  blood test
  mkdir -p "$out/bin"
  blood build audit.main -o "$out/bin/app-audit"
''
