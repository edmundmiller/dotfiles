# Standalone experiment. Nothing in the host configuration selects this build.
{
  pkgs ? import (builtins.getFlake (toString ../..)).inputs.nixpkgs {
    overlays = [ ];
    config = { };
  },
}:
let
  inherit (pkgs) lib stdenv;
  version = "0.0.19";
  archive =
    {
      aarch64-darwin = {
        name = "macos-arm64";
        sha256 = "7cbb55dae59d7224e2d1fb1c6a204a4d360105c258f7a8a0e463637ced922128";
      };
      x86_64-linux = {
        name = "linux-x86_64";
        sha256 = "1ed9c1a22f26a5de04901a0cd2ac4e5dc86fc74dc1151231d30cc01f88a1b9c8";
      };
      aarch64-linux = {
        name = "linux-arm64";
        sha256 = "248d179c4d42c238a05ab8508b5de2c9ee32782290532274e8056393e46d1e90";
      };
    }
    .${stdenv.hostPlatform.system};
  verifyRev = "2d107f137191b2c89b36998034017627a48fbf34";
  verifySource = pkgs.fetchurl {
    url = "https://codeload.github.com/anomalyco/blood/tar.gz/${verifyRev}";
    hash = "sha256-qsPwCVj8aIVIueembN+iH07uM5sEiReV3VyWDY5kmz0=";
  };
  verify = pkgs.runCommand "blood-verify" { } ''
    dir="$out/pkg/verify"
    mkdir -p "$dir"
    tar xzf ${verifySource} -C "$dir" --strip-components=3 blood-${verifyRev}/pkg/verify
  '';
  blood = pkgs.stdenvNoCC.mkDerivation {
    pname = "blood";
    inherit version;
    src = pkgs.fetchurl {
      url = "https://github.com/anomalyco/blood/releases/download/v${version}/blood-${version}-${archive.name}.tar.gz";
      inherit (archive) sha256;
    };
    nativeBuildInputs = lib.optional stdenv.isLinux pkgs.autoPatchelfHook;
    buildInputs = lib.optional stdenv.isLinux stdenv.cc.cc.lib;
    dontUnpack = true;
    dontStrip = true;
    installPhase = ''
      mkdir -p "$out/bin"
      tar -xzf "$src" -C "$out/bin"
    '';
  };
in
pkgs.stdenvNoCC.mkDerivation {
  pname = "hey-blood";
  version = "0.1.0";
  src = lib.fileset.toSource {
    root = ./.;
    fileset = lib.fileset.unions [
      ./package.blood
      ./package.lock
      ./activation.blood
      ./activation_tests.blood
      ./dispatch.blood
      ./dispatch_tests.blood
      ./fixtures
      ./acceptance
      ./policy_tests.blood
      ./guards.blood
      ./lease.blood
      ./rebuild.blood
      ./tasks.blood
      ./update.blood
      ./nuc.blood
      ./snapshot.blood
      ./macos.blood
      ./desktop.blood
      ./host.blood
      ./inputs.blood
      ./prepare.blood
      ./sup.blood
      ./task_host.c
      ./launcher.c
      ./build
    ];
  };
  nativeBuildInputs = [
    blood
    pkgs.clang
    pkgs.gitMinimal
  ];
  dontConfigure = true;
  dontBuild = true;
  installPhase = ''
    substituteInPlace package.blood --replace-fail 'source: .Blood' 'source: .Path { path: "pkg/verify" }'
    export HEY_VERIFY_SOURCE=${verify}
    export HOME="$TMPDIR/home"
    mkdir -p "$HOME" "$out/bin"
    export HEY_BUILD_PYTHON=${lib.getExe pkgs.python3}
    export HEY_BUILD_FRESHNESS=${../../packages/hey/freshness.py}
    export HEY_HEADERS=${
      lib.fileset.toSource {
        root = ../../packages/hey;
        fileset = lib.fileset.fileFilter (file: file.hasExt "h") ../../packages/hey;
      }
    }
    bash build "$out/bin/hey-blood" ${lib.getExe pkgs.mise}
    bash build "$TMPDIR/controllers" ${lib.getExe pkgs.mise} all ${lib.getExe' pkgs.coreutils "mv"}
    mv "$TMPDIR/controllers/task" "$out/bin/hey-task"
    for family in prepare desktop macos nuc snapshot; do
      mv "$TMPDIR/controllers/$family" "$out/bin/hey-task-$family"
    done
  '';
  passthru = { inherit blood; };
}
