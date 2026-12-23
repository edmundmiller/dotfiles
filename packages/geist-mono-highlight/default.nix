{
  lib,
  stdenvNoCC,
  fetchurl,
}:

stdenvNoCC.mkDerivation {
  pname = "geist-mono-highlight";
  version = "1.000";

  src = fetchurl {
    url = "https://geist-mono-highlight.vercel.app/GeistMonoHighlight.ttf";
    hash = "sha256-TCwxYPNrgUMQ64y87ccQHNupNZm1YMvJp2M/Ko5RLH8=";
  };

  dontUnpack = true;

  installPhase = ''
    runHook preInstall
    install -Dm644 "$src" "$out/share/fonts/truetype/GeistMonoHighlight.ttf"
    runHook postInstall
  '';

  meta = {
    description = "Language-agnostic syntax-highlighting color font by Shu Ding, based on Geist Mono";
    homepage = "https://geist-mono-highlight.vercel.app";
    license = lib.licenses.ofl;
    platforms = lib.platforms.all;
  };
}
