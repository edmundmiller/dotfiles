{
  blood,
  clang,
  lib,
  runCommand,
}:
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
  ''
