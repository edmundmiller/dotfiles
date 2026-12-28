{
  lib,
  stdenvNoCC,
  fetchurl,
  unzip,
}:

stdenvNoCC.mkDerivation (finalAttrs: {
  pname = "bloodify";
  version = "0.2.0";

  src = fetchurl {
    url = "https://github.com/awesamarth/bloodify/releases/download/v${finalAttrs.version}/Bloodify-${finalAttrs.version}-arm64.zip";
    hash = "sha256-2m68eDT21tD9tv8bULHKV8f/SUXotVOaMbp3kDoTWk4=";
  };

  nativeBuildInputs = [ unzip ];
  dontUnpack = true;
  dontFixup = true;

  installPhase = ''
    runHook preInstall
    mkdir -p "$out/Applications"
    unzip -q "$src" 'Bloodify.app/*' -d "$out/Applications"
    runHook postInstall
  '';

  meta = {
    description = "Unofficial Spotify player written in Blood for Apple silicon";
    homepage = "https://github.com/awesamarth/bloodify";
    license = lib.licenses.mit;
    sourceProvenance = [ lib.sourceTypes.binaryNativeCode ];
    platforms = [ "aarch64-darwin" ];
  };
})
