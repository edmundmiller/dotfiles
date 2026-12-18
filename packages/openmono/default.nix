# packages/openmono/default.nix
#
# OpenMono: monospace family for code and terminals (90 styles, ligatures
# that keep their cells). Editor cut; terminals use openmono-nerd.
#
# Vendored from nixpkgs b907cd5 (PR #596814) because the locked nixpkgs
# (18b9261, 2026-07) predates the merge. Swap consumers to pkgs.openmono
# and delete this directory once the lock passes b907cd5.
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
  pname = "openmono";
  version = "1.002";

  strictDeps = true;

  outputs = [
    "out"
    "webfont"
  ];

  src = fetchurl {
    url = "https://github.com/anomalyco/openmono/releases/download/v${finalAttrs.version}/OpenMono-${finalAttrs.version}.zip";
    hash = "sha256-KwfTgROJPYysY5irBdJ/Ngq1BdCkE+sYNN8No97RYTs=";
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
    description = "Monospace font family for code and terminals with ligatures, nine weights and five widths";
    homepage = "https://github.com/anomalyco/openmono";
    changelog = "https://github.com/anomalyco/openmono/releases/tag/v${finalAttrs.version}";
    license = lib.licenses.ofl;
    platforms = lib.platforms.all;
  };
})
