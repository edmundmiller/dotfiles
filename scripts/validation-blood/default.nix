# Standalone so local entrypoints and the CI shadow need no other root-flake outputs.
{
  pkgs ? import (builtins.getFlake (toString ../..)).inputs.nixpkgs {
    overlays = [ ];
    config = { };
  },
  toolchain ? import ../../prototypes/hey-blood {
    inherit pkgs;
    misePath = "/unused/mise";
    rom = pkgs.coreutils;
  },
}:
let
  inherit (pkgs) lib;
  bloodFiles =
    includeTests:
    lib.fileset.unions (
      lib.mapAttrsToList (name: _: ./. + "/${name}") (
        lib.filterAttrs (
          name: kind:
          kind == "regular"
          && lib.hasSuffix ".blood" name
          && (includeTests || !(lib.hasSuffix "_tests.blood" name))
        ) (builtins.readDir ./.)
      )
    );
  bloodSource = lib.fileset.toSource {
    root = ./.;
    fileset = lib.fileset.unions [
      (bloodFiles false)
      ./snapshot_metadata.c
    ];
  };
  package = pkgs.stdenvNoCC.mkDerivation {
    pname = "validation-blood";
    version = "0.1.0";
    src = bloodSource;
    nativeBuildInputs = [ toolchain.blood ];
    dontConfigure = true;
    buildPhase = ''
      runHook preBuild
      export HOME="$TMPDIR" BLOOD_JOBS="$NIX_BUILD_CORES"
      # No registry access or test dependency is required by the runner.
      substituteInPlace package.blood --replace-fail ', test_deps: [Dep { name: "verify", source: .Blood }]' ""
      blood build -o validation-blood
      runHook postBuild
    '';
    installPhase = ''
      runHook preInstall
      install -Dm755 validation-blood "$out/bin/validation-blood"
      runHook postInstall
    '';
    meta.mainProgram = "validation-blood";
  };
  tests =
    pkgs.runCommand "validation-blood-tests"
      {
        nativeBuildInputs = [
          toolchain.blood
          pkgs.bash
          pkgs.gitMinimal
          pkgs.python3
        ];
        src = lib.fileset.toSource {
          root = ../..;
          fileset = lib.fileset.unions [
            (bloodFiles true)
            ./compare.py
            ./default.nix
            ./launch
            ./launcher_cases.py
            ../../bin/hey.d/check
            ../../bin/hey.d/.lib/machine-lock
            ../../bin/qa-changed
            ./oracle_cases.py
            ./snapshot_metadata.c
            ../validation.py
            ../../tests/test_validation.py
          ];
        };
      }
      ''
        export HOME="$TMPDIR" BLOOD_JOBS="$NIX_BUILD_CORES"
        cp -R "$src" source
        chmod -R u+w source
        cd source
        git init --quiet
        git add .
        git -c user.name=Validation -c user.email=validation@example.invalid commit -qm fixture
        cd scripts/validation-blood
        mkdir -p pkg
        cp -R ${toolchain.verify}/pkg/verify pkg/verify
        chmod -R u+w pkg
        printf 'Workspace { members: [".", "pkg/verify"] }\n' > workspace.blood
        substituteInPlace package.blood --replace-fail 'source: .Blood' 'source: .Path { path: "pkg/verify" }'
        blood test ./*_tests.blood
        blood check
        blood lint
        export BLOOD_VALIDATION_BINARY=${lib.getExe package}
        export BLOOD_VALIDATION_FIXTURES="$TMPDIR/fixtures"
        python3 -B compare.py
        python3 -B launcher_cases.py
        PYTHONPATH="$PWD/../.." python3 -B oracle_cases.py
        touch "$out"
      '';
in
{
  inherit package tests;
}
