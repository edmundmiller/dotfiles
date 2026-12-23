{
  lib,
  inputs,
  stdenvNoCC,
  buildNpmPackage,
  nodejs,
  fetchurl,
  linkFarm,
}:
let
  inherit (inputs.nixpkgs-jj.legacyPackages.${stdenvNoCC.hostPlatform.system})
    cargo
    rustc
    rustPlatform
    ;
  npmSource =
    root: entry:
    lib.fileset.toSource {
      inherit root;
      fileset = lib.fileset.unions [
        (root + "/package.json")
        (root + "/package-lock.json")
        entry
      ];
    };
  ui = buildNpmPackage {
    pname = "tinytype-ui";
    version = "0.1.0";
    src = npmSource ./ui ./ui/main.ts;
    npmDepsHash = "sha256-Wk3lvs5rZ8XACoEIyxcbS/GCevzUIDyivAUDvCIKers=";
    npmFlags = [ "--ignore-scripts" ];
    installPhase = ''
      install -Dm644 dist/ui.js "$out/ui.js"
    '';
  };
  engine = buildNpmPackage {
    pname = "tinytype-engine";
    version = "0.1.0";
    src = npmSource ./engine ./engine/tinyfix-worker.mjs;
    npmDepsHash = "sha256-I9TSUDv54mnZPjgg6znuPE5Qo5BNCdDKRDX1wA+cVo0=";
    npmFlags = [ "--ignore-scripts" ];
    dontNpmBuild = true;
    installPhase = ''
      mkdir -p "$out"
      cp -R node_modules package.json tinyfix-worker.mjs "$out/"
    '';
  };
  manifest = builtins.fromJSON (builtins.readFile ./engine/models.json);
  models = linkFarm "tinytype-models" (
    lib.mapAttrsToList (name: sha256: {
      inherit name;
      path = fetchurl {
        url = "https://huggingface.co/paperweight/tinyfix/resolve/${manifest.revision}/${name}";
        inherit sha256;
      };
    }) manifest.files
  );
  # Host Xcode and ad-hoc signing must stay local.
  local = {
    version = "0.1.0";
    __noChroot = true;
    preferLocalBuild = true;
    allowSubstitutes = false;
    dontFixup = true;
    meta.platforms = [ "aarch64-darwin" ];
  };
  xcode = local // {
    MACOSX_DEPLOYMENT_TARGET = "15.0";
    preBuild = ''
      export PATH="$PATH:/usr/bin:/bin"
      unset DEVELOPER_DIR SDKROOT
      export DEVELOPER_DIR="$(/usr/bin/xcode-select -p)"
      export SDKROOT="$(/usr/bin/xcrun --sdk macosx --show-sdk-path)"
      export HOME="$TMPDIR/tinytype-home"
      mkdir -p "$HOME"
    '';
  };
  helper = stdenvNoCC.mkDerivation (
    xcode
    // {
      pname = "tinytype-helper";
      src = lib.fileset.toSource {
        root = ./native;
        fileset = lib.fileset.unions [
          ./native/FocusedText.swift
          ./native/AccessibilityGuide.swift
          ./native/PassiveVoice.swift
        ];
      };
      buildPhase = ''
        runHook preBuild
        /usr/bin/xcrun swiftc -O -parse-as-library FocusedText.swift AccessibilityGuide.swift PassiveVoice.swift -o focused-text
        runHook postBuild
      '';
      installPhase = "install -Dm755 focused-text $out/bin/focused-text";
    }
  );
  binary = stdenvNoCC.mkDerivation (
    xcode
    // {
      pname = "tinytype-rust";
      src = lib.fileset.toSource {
        root = ./.;
        fileset = lib.fileset.unions [
          ./Cargo.toml
          ./Cargo.lock
          ./src
        ];
      };
      # Rune intentionally carries a patched tiny-skia-path alongside crates.io's
      # same-version crate. Separate per-source vendor directories preserve both.
      cargoDeps = rustPlatform.fetchCargoVendor {
        src = lib.fileset.toSource {
          root = ./.;
          fileset = ./Cargo.lock;
        };
        hash = "sha256-I1LDu4JigrpiZizzkuT2sFq55Kg09MBrfmgduTbxhAU=";
      };
      nativeBuildInputs = [
        cargo
        rustc
        rustPlatform.cargoSetupHook
      ];
      env = {
        CC = "/usr/bin/clang";
        CXX = "/usr/bin/clang++";
        AR = "/usr/bin/ar";
        CARGO_TARGET_AARCH64_APPLE_DARWIN_LINKER = "/usr/bin/clang";
        CARGO_PROFILE_RELEASE_BUILD_OVERRIDE_STRIP = "none";
      };
      buildPhase = ''
        runHook preBuild
        mkdir -p ui
        ln -s ${ui} ui/dist
        # rune-text embeds fonts from its git workspace's rune/assets, which
        # per-crate vendoring drops. Point that path at the vendored rune crate.
        for text in "$NIX_BUILD_TOP"/cargo-deps-vendor/source-git-*/rune-text-*; do
          git_source="$(dirname "$text")"
          mkdir -p "$git_source/rune"
          ln -sfn "$(echo "$git_source"/rune-0.*)/assets" "$git_source/rune/assets"
        done
        cargo build --frozen --release -j "$NIX_BUILD_CORES"
        runHook postBuild
      '';
      doCheck = true;
      checkPhase = ''
        runHook preCheck
        cargo test --frozen --release -j "$NIX_BUILD_CORES"
        runHook postCheck
      '';
      installPhase = "install -Dm755 target/release/tinytype $out/bin/tinytype";
    }
  );
in
stdenvNoCC.mkDerivation (
  local
  // {
    pname = "tinytype";
    src = lib.fileset.toSource {
      root = ./.;
      fileset = lib.fileset.unions [
        ./app
        ./scripts/bundle-app.sh
      ];
    };
    dontBuild = true;
    installPhase = ''
      runHook preInstall
      bash scripts/bundle-app.sh ${binary}/bin/tinytype ${helper}/bin/focused-text \
        ${nodejs}/bin/node ${engine} ${models} "$out/Applications/TinyType.app"
      mkdir -p "$out/bin"
      ln -s "$out/Applications/TinyType.app/Contents/MacOS/tinytype" "$out/bin/tinytype"
      runHook postInstall
    '';
    passthru = {
      inherit
        engine
        models
        ui
        binary
        helper
        ;
    };
    meta = local.meta // {
      description = "Offline macOS autocorrect with TinyFix and Rune (host-Xcode build)";
      license = lib.licenses.mit;
      mainProgram = "tinytype";
    };
  }
)
