{
  pkgs,
  bun,
  git,
  lib,
  python3,
  symlinkJoin,
  writeShellApplication,
}:
let
  inherit ((import ../../prototypes/hey-blood { inherit pkgs; })) blood;
  bloodHarness = import ./blood/default.nix {
    inherit
      blood
      bun
      git
      lib
      python3
      symlinkJoin
      writeShellApplication
      ;
    inherit (pkgs) clang;
    inherit (pkgs) runCommand;
  };
  command =
    name: verb: runtimeInputs:
    writeShellApplication {
      inherit name runtimeInputs;
      text = ''
        exec ${bloodHarness.app}/bin/package-harness-blood ${verb} "$@"
      '';
    };
in
symlinkJoin {
  name = "package-harness-1.0.0";
  paths = [
    (command "pkg-list" "pkg-list" [ ])
    (command "pkg-check" "pkg-check" [
      bun
      git
      python3
    ])
    (command "pkg-audit" "pkg-audit" [ ])
  ];
  meta = {
    description = "Read-only package maintainer checks";
    license = lib.licenses.mit;
    platforms = lib.platforms.unix;
  };
}
