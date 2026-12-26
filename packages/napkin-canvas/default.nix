{
  lib,
  stdenvNoCC,
  fetchurl,
  unzip,
}:
stdenvNoCC.mkDerivation (finalAttrs: {
  pname = "napkin-canvas";
  version = "0.2.2";

  src = fetchurl {
    url = "https://github.com/rassul-red/napkin-canvas/releases/download/v${finalAttrs.version}/Napkin-Canvas-${finalAttrs.version}-macos-arm64.zip";
    hash = "sha256-EkV6l+S6DF7haTPYCXDhGyZpieCR8uoeylhjm6IVVLM=";
  };

  nativeBuildInputs = [ unzip ];
  dontUnpack = true;
  # Keep the bundle signature intact. The app executable also serves as the CLI.
  dontFixup = true;
  installPhase = ''
    runHook preInstall
    mkdir -p "$out/Applications" "$out/bin"
    unzip -q "$src" -d "$out/Applications"
    ln -s "$out/Applications/Napkin Canvas.app/Contents/MacOS/napkin" "$out/bin/napkin"
    test -x "$out/bin/napkin"
    runHook postInstall
  '';

  meta = {
    description = "Local canvas for reviewing and editing HTML designs with coding agents";
    homepage = "https://github.com/rassul-red/napkin-canvas";
    license = lib.licenses.mit;
    sourceProvenance = [ lib.sourceTypes.binaryNativeCode ];
    platforms = [ "aarch64-darwin" ];
    mainProgram = "napkin";
  };
})
