{
  lib,
  inputs,
  stdenvNoCC,
  fetchFromGitHub,
  fetchurl,
  cmake,
  pkg-config,
  python3,
  unzip,
  writeShellScriptBin,
}:
let
  # Hex 3.4+'s Oxc dependencies require Rust >= 1.97.
  inherit (inputs.nixpkgs-jj.legacyPackages.${stdenvNoCC.hostPlatform.system})
    cargo
    rustc
    rustPlatform
    ;
in
stdenvNoCC.mkDerivation (finalAttrs: {
  pname = "hex";
  version = "3.7.0";

  src = fetchFromGitHub {
    owner = "anomalyco";
    repo = "hex";
    rev = "v${finalAttrs.version}";
    hash = "sha256-C1Fw0IzGa1R461ib0y6kDDyHyZC0TXWeonJ+DKSWMB8=";
  };

  patches = [
    ./patches/0003-nix-swift-macro-build.patch
  ];

  # Refreshed from this release's Cargo.lock by update.py.
  cargoDeps = rustPlatform.importCargoLock {
    lockFile = "${finalAttrs.src}/Cargo.lock";
    outputHashes = {
      "accesskit_atspi_common-0.21.1" = "sha256-MvHOB1CsrDA6Qbudf8ZREz7vEhJI5f58T+sSyU40Q0w=";
      "transcribe-cpp-0.6.0" = "sha256-11D+LltxUsXIrbCZvsOxXbS7KfofIHzMWvbCDxHpMks=";
      "transcribe-rs-0.3.11" = "sha256-MJJiug3LfbKsuHcL2+LJk95+j5kk/MWzb5ihdBlHLmE=";
    };
  };

  # Reuse this exact release's icons, command SDK, driver, and native runtime
  # libraries. Its executable is replaced with our source-built binary below.
  releaseBundle = fetchurl {
    url = "https://github.com/anomalyco/hex/releases/download/v${finalAttrs.version}/hex-${finalAttrs.version}-macos-arm64.zip";
    hash = "sha256-jR+lrQFVa86BuZHvNdhz6QqmYahMd1k1h0dkObjx26I=";
  };

  nativeBuildInputs = [
    cargo
    rustc
    rustPlatform.cargoSetupHook
    cmake
    pkg-config
    python3
    unzip
    # Swift bridges in Cargo dependencies invoke `swift build` themselves.
    # Like Quill, avoid a nested sandbox and give SwiftPM writable directories.
    (writeShellScriptBin "swift" ''
      if [ "$1" = build ]; then
        shift
        exec /usr/bin/xcrun swift build --disable-sandbox \
          --cache-path "$TMPDIR/hex-swift-cache" \
          --config-path "$TMPDIR/hex-swift-config" \
          --security-path "$TMPDIR/hex-swift-security" "$@"
      fi
      exec /usr/bin/xcrun swift "$@"
    '')
  ];
  dontUseCmakeConfigure = true;
  dontFixup = true;

  # Like packages/quill: host Xcode, not a hermetic or cacheable Nix build.
  # Requires sandbox = relaxed or false; strict sandboxing rejects __noChroot.
  __noChroot = true;
  preferLocalBuild = true;
  allowSubstitutes = false;

  env = {
    HEX_NIX_MANAGED = "1";
    # Upstream local builds disable all updater checks and installation actions.
    HEX_LOCAL_BUILD = "1";
    MACOSX_DEPLOYMENT_TARGET = "15.0";
    CC = "/usr/bin/clang";
    CXX = "/usr/bin/clang++";
    AR = "/usr/bin/ar";
    CARGO_TARGET_AARCH64_APPLE_DARWIN_LINKER = "/usr/bin/clang";
    CMAKE_ARGS = "-DGGML_NATIVE=OFF";
    # Rust 1.96's debuginfo stripping misaligns proc-macro dylibs on macOS 27.
    # Build dependencies are not shipped: https://github.com/rust-lang/rust/issues/157750
    CARGO_PROFILE_RELEASE_BUILD_OVERRIDE_STRIP = "none";
  };

  # Use Cargo directly: buildRustPackage's build/check hooks override the host
  # compiler and linker with Nix clang, even when CC is set explicitly.
  buildPhase = ''
    runHook preBuild
    export PATH="$PATH:/usr/bin:/bin"
    # Override the SDK setup hook before probing host tools.
    unset DEVELOPER_DIR SDKROOT
    export DEVELOPER_DIR="$(/usr/bin/xcode-select -p)"
    export SDKROOT="$(/usr/bin/xcrun --sdk macosx --show-sdk-path)"
    for tool in swiftc metal metallib; do
      if ! /usr/bin/xcrun --find "$tool" >/dev/null 2>&1; then
        echo "hex requires full Xcode 26 or newer with the Metal toolchain ($tool missing)" >&2
        exit 1
      fi
    done
    # xcrun can find a shim even when the optional Metal component is absent.
    /usr/bin/xcrun metal --version
    export LIBCLANG_PATH="$DEVELOPER_DIR/Toolchains/XcodeDefault.xctoolchain/usr/lib"
    export HOME="$TMPDIR/hex-home"
    mkdir -p "$HOME"
    # Rune's git crates read fonts from the sibling `rune` crate
    # (../../../rune/assets); point that workspace path at its vendored copy.
    ln -s rune-0.0.1 "$NIX_BUILD_TOP/cargo-vendor-dir/rune"
    cargo build --frozen --release --target aarch64-apple-darwin -j "$NIX_BUILD_CORES"
    runHook postBuild
  '';

  doCheck = true;
  checkPhase = ''
    runHook preCheck
    cargo test --frozen --release --target aarch64-apple-darwin -j "$NIX_BUILD_CORES" \
      --bin hex audio::linger::tests
    runHook postCheck
  '';

  installPhase = ''
    runHook preInstall
    mkdir -p "$TMPDIR/hex-release" "$out/Applications" "$out/bin"
    unzip -q "$releaseBundle" -d "$TMPDIR/hex-release"
    cp -R "$TMPDIR/hex-release/Hex.app" "$out/Applications/Hex.app"
    app="$out/Applications/Hex.app"
    chmod -R u+w "$app"
    install -m755 target/aarch64-apple-darwin/release/hex "$app/Contents/MacOS/hex"
    # The original signature no longer covers the executable. Ad-hoc signing
    # needs no developer identity, but macOS permissions may need regranting.
    /usr/bin/codesign --force --sign - --entitlements .github/release/hex.entitlements "$app"
    /usr/bin/codesign --verify --deep --strict "$app"
    ln -s "$app/Contents/MacOS/hex" "$out/bin/hex"
    runHook postInstall
  '';

  meta = {
    description = "Local voice dictation (impure host-Xcode build)";
    homepage = "https://github.com/anomalyco/hex";
    license = lib.licenses.mit;
    mainProgram = "hex";
    platforms = [ "aarch64-darwin" ];
  };
})
