{
  blood,
  bun,
  clang,
  git,
  lib,
  python3,
  runCommand,
  symlinkJoin,
  writeShellApplication,
}:
let
  app =
    runCommand "package-harness-blood-app"
      {
        nativeBuildInputs = [
          blood
          clang
        ];
        src = lib.fileset.toSource {
          root = ./.;
          fileset = lib.fileset.unions [
            ./package.blood
            ./src/app.blood
          ];
        };
      }
      ''
        mkdir -p "$TMPDIR/source" "$out/bin" "$TMPDIR/home"
        cp -R "$src"/. "$TMPDIR/source/"
        chmod -R u+w "$TMPDIR/source"
        cd "$TMPDIR/source"
        export HOME="$TMPDIR/home"
        blood build app.main -o "$out/bin/package-harness-blood"
      '';
  command =
    name: verb:
    writeShellApplication {
      inherit name;
      runtimeInputs = [
        bun
        git
        python3
      ];
      text = ''
        exec ${app}/bin/package-harness-blood ${verb} "$@"
      '';
    };
in
symlinkJoin {
  name = "package-harness-blood-1.0.0";
  paths = [
    app
    (command "pkg-list-blood" "pkg-list")
    (command "pkg-check-blood" "pkg-check")
  ];
  meta = {
    description = "Opt-in Blood implementation of the package maintainer harness";
    license = lib.licenses.mit;
    platforms = lib.platforms.unix;
  };
}
