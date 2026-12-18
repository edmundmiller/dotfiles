# packages/openmono-kinky/default.nix
#
# OpenMono Kinky: OpenMono with eleven alternate letter shapes (slashed
# zero, curly-tailed Q, single-storey a, and more) as the defaults.
# Installs beside openmono as its own family.
#
# Vendored from nixpkgs b907cd5 (PR #596814) because the locked nixpkgs
# (18b9261, 2026-07) predates the merge. Swap consumers to
# pkgs.openmono-kinky and delete this directory once the lock passes b907cd5.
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
  pname = "openmono-kinky";
  version = "1.002";

  strictDeps = true;

  outputs = [
    "out"
    "webfont"
  ];

  src = fetchurl {
    url = "https://github.com/anomalyco/openmono/releases/download/v${finalAttrs.version}/OpenMonoKinky-${finalAttrs.version}.zip";
    hash = "sha256-OdCqTxsx7xfUetr6laDHYAVgWH7rgzrfztL78kV4xCU=";
  };

  nativeBuildInputs = [ unzip ];

  installPhase = ''
    runHook preInstall

    find . -iname '*.ttf' -print0 | xargs -0 -r install -m644 -D -t "$out/share/fonts/truetype"
    find . -iname '*.woff2' -print0 | xargs -0 -r install -m644 -D -t "$webfont/share/fonts/woff2"
    install -Dm644 OFL.txt "$out/share/doc/${finalAttrs.pname}/OFL.txt"

    runHook postInstall
  '';

  meta = {
    description = "OpenMono font family with eleven alternate letter shapes";
    homepage = "https://github.com/anomalyco/openmono";
    changelog = "https://github.com/anomalyco/openmono/releases/tag/v${finalAttrs.version}";
    license = lib.licenses.ofl;
    platforms = lib.platforms.all;
  };
})
