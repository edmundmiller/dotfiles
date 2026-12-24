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
  # The package runs Blood tests. Independently replay the existing scenarios
  # with the candidate drivers and a closed compiler dependency set (no Bend).
  tests =
    pkgs.runCommand "hey-native"
      {
        nativeBuildInputs = [
          candidate.blood
          pkgs.clang
          pkgs.git
          pkgs.jq
          pkgs.python3
        ];
        src = lib.fileset.toSource {
          root = ../..;
          fileset = lib.fileset.unions [
            ../../prototypes/hey-blood
            ../../bin/hey
            ../../bin/prune-nuc-deploy-snapshots
            ../../bin/write-nuc-deploy-revision
            (lib.fileset.fileFilter (file: file.hasExt "py" || file.hasExt "h" || file.hasExt "sh") ./.)
          ];
        };
      }
      ''
        export HOME="$TMPDIR"
        cp -R "$src" source
        chmod -R u+w source
        cd source
        export HEY_VERIFY_SOURCE=${candidate.verify}
        export HEY_TEST_BLOOD_SOURCE="$PWD/prototypes/hey-blood"
        export HEY_TEST_DISPATCH_BUILD="$HEY_TEST_BLOOD_SOURCE/build"
        export HEY_TEST_TASK_BINARY=${candidate}/libexec/hey/task
        export HEY_TEST_PREPARE_BINARY=${candidate}/libexec/hey/prepare
        export HEY_TEST_ROM=${lib.getExe unstable.rom}
        export HEY_TEST_LAUNCHER="$PWD/bin/hey"
        export HEY_TEST_DRIVERS="$TMPDIR/drivers"
        substituteInPlace "$HEY_TEST_BLOOD_SOURCE/package.blood" \
          --replace-fail 'source: .Blood' 'source: .Path { path: "pkg/verify" }'
        substituteInPlace "$HEY_TEST_BLOOD_SOURCE"/{freshness_runtime.blood,task_host.c} \
          --replace-fail /usr/bin/env ${lib.getExe' pkgs.coreutils "env"}
        bash "$HEY_TEST_DISPATCH_BUILD" "$TMPDIR/controllers" /unused/mise all
        python3 -B -m unittest discover -v -s packages/hey
        bash "$HEY_TEST_DISPATCH_BUILD" "$TMPDIR/advisory" ${lib.getExe' pkgs.coreutils "true"}
        HEY_TEST_FRESHNESS_DISPATCH="$TMPDIR/advisory" python3 -B -m unittest discover -v \
          -s packages/hey -p test_freshness.py -k timeout -k cancelling
        for family in task desktop macos prepare nuc snapshot; do
          test -x "${candidate}/libexec/hey/$family"
        done
        ${candidate}/bin/hey-task search --help | grep -F 'Usage: hey search'
        ${candidate}/bin/hey-task-prepare agents:prepare --help | grep -F -- '--workspace'
        ${candidate}/bin/agent-run --help >/dev/null
        touch "$out"
      '';
}
