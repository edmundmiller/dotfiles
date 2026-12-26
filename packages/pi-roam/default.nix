{
  lib,
  stdenvNoCC,
  fetchurl,
  _7zz,
}:
stdenvNoCC.mkDerivation {
  pname = "pi-roam";
  version = "1.12.0-202612251826";

  src = fetchurl {
    url = "https://dl.earendil.com/pi-roam-mac/stable/files/Pi-Roam-202612251826.dmg";
    hash = "sha256-vMLlIWgec09MmSiOSrL3FG8pAWlszDQRiFU43z0Q0cI=";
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
