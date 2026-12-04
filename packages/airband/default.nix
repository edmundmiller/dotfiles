{
  lib,
  stdenvNoCC,
  fetchurl,
  _7zz,
}:

stdenvNoCC.mkDerivation (finalAttrs: {
  pname = "airband";
  version = "1.0.0";

  src = fetchurl {
    name = "Airband-${finalAttrs.version}.dmg";
    url = "https://tangled.org/kaeden.codes/airband/artifacts/3n3skepjqdkb4";
    hash = "sha256-opwdFfNc9m3zYV7sNY6NGY5aVM+NBRHo7R8AFpD+V68=";
  };

  nativeBuildInputs = [ _7zz ];
  dontUnpack = true;
  dontFixup = true;

  installPhase = ''
    runHook preInstall
    # Don't extract APFS extended attributes as files inside the signed app.
    7zz x -bso0 -sns- "-o$out/Applications" "$src" 'Airband.app' 'Airband.app/*'
    runHook postInstall
  '';

  meta = {
    description = "Keep supported AirPods in 48 kHz stereo while using the microphone";
    homepage = "https://tangled.org/kaeden.codes/airband";
    license = lib.licenses.mit;
    sourceProvenance = [ lib.sourceTypes.binaryNativeCode ];
    platforms = [ "aarch64-darwin" ];
  };
})
