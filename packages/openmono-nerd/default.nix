# packages/openmono-nerd/default.nix
#
# OpenMono Nerd: OpenMono with single-cell Nerd Fonts icons, for terminals.
# Every character and icon is one cell wide, so grid columns hold.
#
# Vendored from nixpkgs b907cd5 (PR #596814) because the locked nixpkgs
# (18b9261, 2026-07) predates the merge. Swap consumers to
# pkgs.openmono-nerd and delete this directory once the lock passes b907cd5.
#
# Adapted from upstream: the locked nixpkgs has no installFonts hook, so
# the hook's layout is spelled out below (ttf -> out, woff2 -> webfont).
{
  lib,
  stdenvNoCC,
  fetchurl,
  unzip,
}:

stdenvNoCC.mkDerivation (finalAttrs: {
  pname = "openmono-nerd";
  version = "1.002";

  strictDeps = true;

  outputs = [
    "out"
    "webfont"
  ];

  src = fetchurl {
    url = "https://github.com/anomalyco/openmono/releases/download/v${finalAttrs.version}/OpenMonoNerd-${finalAttrs.version}.zip";
    hash = "sha256-d+y+P6KSSFQ7Z5+KnbsWcHB0ND3+BvtCvSM/tdEVSeo=";
  };

  nativeBuildInputs = [ unzip ];

  installPhase = ''
    runHook preInstall

    find . -iname '*.ttf' -print0 | xargs -0 -r install -m644 -D -t "$out/share/fonts/truetype"
    find . -iname '*.woff2' -print0 | xargs -0 -r install -m644 -D -t "$webfont/share/fonts/woff2"
    install -Dm644 -t "$out/share/doc/${finalAttrs.pname}" OFL.txt NERD-FONTS.md
    cp -r licenses "$out/share/doc/${finalAttrs.pname}/licenses"

    runHook postInstall
  '';

  meta = {
    description = "OpenMono font with single-cell Nerd Fonts icons for terminals";
    homepage = "https://github.com/anomalyco/openmono";
    changelog = "https://github.com/anomalyco/openmono/releases/tag/v${finalAttrs.version}";
    license =
      with lib.licenses;
      AND [
        ofl
        mit
        bitstreamVera
        cc-by-40
        unlicense
        asl20
      ];
    platforms = lib.platforms.all;
  };
})
