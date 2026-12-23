{
  lib,
  stdenvNoCC,
  fetchurl,
  _7zz,
}:
stdenvNoCC.mkDerivation {
  pname = "pi-roam";
  version = "1.10.0-202612211633";

  src = fetchurl {
    url = "https://dl.earendil.com/pi-roam-mac/stable/files/Pi-Roam-202612211633.dmg";
    hash = "sha256-CjGYgeAxNHQANMXBHCnsHPdT3+MhGTal+jBEogMcK9w=";
  };

  nativeBuildInputs = [ _7zz ];
  dontUnpack = true;
  # Preserve the developer signature and notarization of the downloaded app.
  dontFixup = true;

  installPhase = ''
    runHook preInstall
    7zz x -bso0 -sns- "-o$TMPDIR/roam" "$src" 'Pi Roam/Pi Roam.app' 'Pi Roam/Pi Roam.app/*'
    mkdir -p "$out/Applications"
    mv "$TMPDIR/roam/Pi Roam/Pi Roam.app" "$out/Applications/"
    /usr/bin/codesign --verify --deep --strict "$out/Applications/Pi Roam.app"
    runHook postInstall
  '';

  meta = {
    description = "Pi Roam desktop companion for the Pi coding agent";
    homepage = "https://pi.dev/roam";
    license = lib.licenses.unfree;
    sourceProvenance = [ lib.sourceTypes.binaryNativeCode ];
    platforms = [ "aarch64-darwin" ];
  };
}
