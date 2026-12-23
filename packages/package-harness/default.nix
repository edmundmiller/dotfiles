{
  pkgs,
  bun,
  git,
  lib,
  python3,
  symlinkJoin,
  writeShellApplication,
  bloodNames ? false,
}:
let
  inherit ((import ../../prototypes/hey-blood { inherit pkgs; })) blood;
  app = pkgs.callPackage ./blood { inherit blood; };
  suffix = lib.optionalString bloodNames "-blood";
  command =
    verb: runtimeInputs:
    writeShellApplication {
      name = verb + suffix;
      inherit runtimeInputs;
      text = ''
        exec ${app}/bin/package-harness-blood ${verb} "$@"
      '';
    };
in
symlinkJoin {
  name = "package-harness${suffix}-1.0.0";
  paths = [
    (command "pkg-list" [ ])
    (command "pkg-check" [
      bun
      git
      python3
    ])
    (command "pkg-audit" [ ])
  ]
  ++ lib.optional bloodNames app;
  meta = {
    description = "Read-only package maintainer checks";
    license = lib.licenses.mit;
    platforms = lib.platforms.unix;
  };
}
