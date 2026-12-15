{
  lib,
  stdenv,
  fetchFromGitHub,
  inputs,
}:
stdenv.mkDerivation (finalAttrs: {
  pname = "neorex";
  version = "0.3.2";

  src = fetchFromGitHub {
    owner = "alexrlocke";
    repo = "neorex";
    tag = "v${finalAttrs.version}";
    hash = "sha256-SrK1uQNRFs18xO1xQXpMa0EtBgIhh/MHjVbkNW1bVks=";
  };

  # Host nixpkgs stops at Zig 0.15. nixpkgs-jj already carries Zig 0.17.
  # The zon file's only dependency is a lazy Ghostty pin for -Dgolden tests.
  nativeBuildInputs = [
    inputs.nixpkgs-jj.legacyPackages.${stdenv.hostPlatform.system}.zig_0_17.hook
  ];

  meta = {
    description = "Rex-native Neovim frontend that opens splits as Rex panes";
    homepage = "https://github.com/alexrlocke/neorex";
    license = lib.licenses.mit;
    mainProgram = "neorex";
    platforms = lib.platforms.darwin;
  };
})
