{
  lib,
  stdenvNoCC,
  fetchurl,
}:

let
  rev = "af4222c3fc2cca9315d18497eb586ce90ff28d8c";
  fetchDist =
    name: hash:
    fetchurl {
      url = "https://raw.githubusercontent.com/context-dot-dev/slopsans/${rev}/dist/${name}";
      inherit hash;
    };
  font = fetchDist "SlopSans.ttf" "sha256-4wWeAZn1LgZw/4JWWfD48Nh+QXy2tdc0Sxp4ZJUt0SI=";
  ofl = fetchDist "OFL.txt" "sha256-XdVI0xqF91bgHWPgDX+vHjJBA+0+kQL8u6vyzC223Tk=";
  ecogpt = fetchDist "EcoGPT-LICENSE.txt" "sha256-21AmmkPt6r/BTthncThbhZSjpNpv/nOVKP3x2BZJWVQ=";
in
stdenvNoCC.mkDerivation {
  pname = "slop-sans";
  version = "0-unstable-2026-12-24";

  dontUnpack = true;

  # Upstream requires both licenses to travel with the font.
  installPhase = ''
    runHook preInstall
    install -Dm644 ${font} "$out/share/fonts/truetype/SlopSans.ttf"
    install -Dm644 ${ofl} "$out/share/doc/slop-sans/OFL.txt"
    install -Dm644 ${ecogpt} "$out/share/doc/slop-sans/EcoGPT-LICENSE.txt"
    runHook postInstall
  '';

  meta = {
    description = "Inter-based font that underlines AI cliches through OpenType contextual alternates";
    homepage = "https://github.com/context-dot-dev/slopsans";
    license = lib.licenses.ofl;
    platforms = lib.platforms.all;
  };
}
