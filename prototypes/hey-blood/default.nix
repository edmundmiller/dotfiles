# Pinned Blood toolchain and native hey package. Also buildable with nix build -f.
{
  pkgs ? import (builtins.getFlake (toString ../..)).inputs.nixpkgs {
    overlays = [ ];
    config = { };
  },
  misePath ? pkgs.lib.getExe pkgs.mise,
  rom ?
    (import (builtins.getFlake (toString ../..)).inputs.nixpkgs-unstable {
      overlays = [ ];
      config = { };
    }).rom,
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
  release = pkgs.stdenvNoCC.mkDerivation {
    pname = "blood";
    inherit version;
    src = pkgs.fetchurl {
      url = "https://github.com/anomalyco/blood/releases/download/v${version}/blood-${version}-${archive.name}.tar.gz";
      inherit (archive) sha256;
    };
    nativeBuildInputs = lib.optionals stdenv.isLinux [
      pkgs.patchelf
      pkgs.clang
      pkgs.lld
    ];
    dontUnpack = true;
    dontStrip = true;
    dontPatchELF = true;
    installPhase = ''
      mkdir -p "$out/bin"
      tar -xzf "$src" -C "$out/bin"
    ''
    + lib.optionalString stdenv.isLinux ''
      # Blood seals std-store against the exact compiler executable. Rebuild
      # it after changing the interpreter, using the matching release source.
      for prog in blood blood-dev; do
        patchelf --set-interpreter ${stdenv.cc.bintools.dynamicLinker} "$out/bin/$prog"
      done
      tar xzf ${verifySource} --strip-components=1
      export HOME=$TMPDIR BLOOD_CC=${lib.getExe pkgs.clang} BLOOD_JOBS=$NIX_BUILD_CORES
      rm -rf "$out/bin/std-store"
      "$out/bin/blood" build --std-store "$out/bin/std-store"
    '';
  };
  toolchainPath = lib.makeBinPath [
    pkgs.llvmPackages.clang
    pkgs.llvmPackages.lld
  ];
  blood = pkgs.stdenvNoCC.mkDerivation {
    pname = "blood";
    inherit version;
    nativeBuildInputs = [ pkgs.makeBinaryWrapper ];
    dontUnpack = true;
    installPhase = ''
      mkdir -p "$out/bin"
      for prog in blood blood-dev; do
        makeWrapper ${release}/bin/$prog "$out/bin/$prog" \
          --set-default BLOOD_CC ${lib.getExe pkgs.llvmPackages.clang} \
          --suffix PATH : ${toolchainPath}
      done
    '';
    meta.mainProgram = "blood";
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
      ./freshness.blood
      ./freshness_tests.blood
      ./freshness_policy_tests.blood
      ./freshness_runtime.blood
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
      ./asus.blood
      ./host.blood
      ./help.blood
      ./inputs.blood
      ./prepare.blood
      ./sup.blood
      ./task_host.c
      ./launcher.c
      ./build
      ./build-agent-run
      ./agent-run/package.blood
      ./agent-run/package.lock
      ./agent-run/receipt_arguments.blood
      ./agent-run/receipt_help.blood
      ./agent-run/receipt_commands.blood
      ./agent-run/receipt_create.blood
      ./agent-run/receipt_vcs.blood
      ./agent-run/receipt_json.blood
      ./agent-run/receipt_closeout.blood
      ./agent-run/receipt_sweep.blood
      ./agent-run/receipt_policy.blood
      ./agent-run/receipt_policy_tests.blood
      ./agent-run/receipt_storage_tests.blood
    ];
  };
  nativeBuildInputs = [
    blood
    pkgs.clang
    pkgs.gitMinimal
    pkgs.jq
  ];
  dontConfigure = true;
  dontBuild = true;
  installPhase = ''
    substituteInPlace package.blood --replace-fail 'source: .Blood' 'source: .Path { path: "pkg/verify" }'
    # Both advisory launchers need an absolute env even in the Linux sandbox.
    substituteInPlace freshness_runtime.blood task_host.c \
      --replace-fail /usr/bin/env ${lib.getExe' pkgs.coreutils "env"}
    export HEY_VERIFY_SOURCE=${verify}
    export HOME="$TMPDIR/home"
    mkdir -p "$HOME" "$out/bin"
    export HEY_HEADERS=${
      lib.fileset.toSource {
        root = ../../packages/hey;
        fileset = lib.fileset.fileFilter (file: file.hasExt "h") ../../packages/hey;
      }
    }
    export HEY_BUILD_ROM=${lib.getExe rom}
    bash build "$out/bin/hey" ${lib.escapeShellArg misePath}
    bash build "$out/libexec/hey" ${lib.escapeShellArg misePath} all ${lib.getExe' pkgs.coreutils "mv"}
    ln -s hey "$out/bin/hey-blood"
    ln -s ../libexec/hey/task "$out/bin/hey-task"
    for family in prepare desktop macos nuc snapshot; do
      ln -s "../libexec/hey/$family" "$out/bin/hey-task-$family"
    done
    bash build-agent-run "$out/bin/agent-run"
  '';
  passthru = { inherit blood verify; };
  meta = {
    mainProgram = "hey";
    description = "Compatibility spelling for project-local mise tasks";
    license = lib.licenses.mit;
    platforms = [
      "aarch64-darwin"
      "aarch64-linux"
      "x86_64-linux"
    ];
  };
}
