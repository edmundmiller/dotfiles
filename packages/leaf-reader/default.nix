{
  lib,
  stdenv,
  inputs,
  fetchFromGitHub,
  pkg-config,
  alsa-lib,
  fontconfig,
  makeFontsConf,
  dejavu_fonts,
  cmake,
  sqlite,
  zlib,
  swiftPackages,
  apple-sdk_26,
  gitMinimal,
  jujutsu,
  luajit,
}:
let
  # Wasmtime 50 requires Rust >= 1.97; keep the host package set unchanged.
  rustPlatform = inputs.nixpkgs-jj.legacyPackages.${stdenv.hostPlatform.system}.rustPlatform;
in
rustPlatform.buildRustPackage {
  pname = "leaf-reader";
  version = "0.21.1-unstable-ee7fc96";

  src = fetchFromGitHub {
    owner = "DeepanshuMishraa";
    repo = "leaf";
    rev = "ee7fc9605152eb0839c090de69dff499aa705845";
    hash = "sha256-sAjjo3ZVIK8A8qpsi3/bS/kFALFX2BoHUaVk1UsRZ5k=";
  };

  cargoHash = "sha256-jZ+eS8dnn3ZTjH0Hlx7Vgf20imuaxcA/wpEUH1dinvk=";
  patches = [
    ./patches/0001-declarative-rex-plugin.patch
    ./patches/0002-native-helpers.patch
    ./patches/0003-recorded-head.patch
    ./patches/0004-design-drafts.patch
    ./patches/0005-forge-snapshot.patch
  ];

  nativeBuildInputs = [
    cmake
    pkg-config
    rustPlatform.bindgenHook
  ]
  ++ lib.optionals stdenv.hostPlatform.isDarwin [ swiftPackages.swift ];
  dontUseCmakeConfigure = true;
  buildInputs = [
    fontconfig
    sqlite
  ]
  ++ lib.optionals stdenv.hostPlatform.isLinux [
    alsa-lib
    zlib
  ]
  ++ lib.optionals stdenv.hostPlatform.isDarwin [ apple-sdk_26 ];
  nativeCheckInputs = [
    gitMinimal
    jujutsu
    luajit
  ];
  preCheck = ''
    export HOME="$TMPDIR/leaf-home"
    mkdir -p "$HOME"
  ''
  + lib.optionalString stdenv.hostPlatform.isLinux ''
    export FONTCONFIG_FILE=${makeFontsConf { fontDirectories = [ dejavu_fonts ]; }}
    export LD_LIBRARY_PATH=${lib.makeLibraryPath [ fontconfig ]}
  '';
  postCheck = ''
    luajit tests/rex.lua
  '';

  postInstall = ''
    install -Dm644 LICENSE.assimp "$out/share/doc/leaf/LICENSE.assimp"
    mkdir -p "$out/share/leaf-reader"
    cp -r lua/leaf "$out/share/leaf-reader/"
  '';
  # Fontique loads fontconfig dynamically, so the linker drops its search path.
  postFixup = lib.optionalString stdenv.hostPlatform.isLinux ''
    patchelf --add-rpath ${lib.makeLibraryPath [ fontconfig ]} "$out/bin/leaf"
  '';

  meta = {
    description = "Terminal document and diff reader with a native Rex palette";
    homepage = "https://github.com/DeepanshuMishraa/leaf";
    license = lib.licenses.mit;
    mainProgram = "leaf";
    platforms = lib.platforms.unix;
  };
}
