{
  lib,
  stdenvNoCC,
  fetchurl,
  unzip,
}:

stdenvNoCC.mkDerivation {
  pname = "crypt";
  version = "0.3.2";

  src = fetchurl {
    # Pinned redirect target of https://anoma.ly/release/crypt/desktop/stable/macos-arm64
    url = "https://anoma.ly/release/crypt/files/844709ef84dc2c76b5009621975727eae1c63dc5ad9bdf461eeb82e06b10e7a2/Crypt-macos-arm64.zip";
    hash = "sha256-hEcJ74TcLHa1AJYhl1cn6uHGPcWtm99GHuuC4GsQ56I=";
  };

  nativeBuildInputs = [ unzip ];
  dontUnpack = true;
  dontFixup = true;

  installPhase = ''
    runHook preInstall
    mkdir -p "$out/bin"
    unzip -q "$src" 'Crypt.app/*' -d "$out/Applications"
    ln -s ../Applications/Crypt.app/Contents/Helpers/inboxctl "$out/bin/inboxctl"
    runHook postInstall
  '';

  meta = {
    description = "Local-first desktop and browser email client";
    homepage = "https://github.com/anomalyco/crypt";
    license = lib.licenses.unfree;
    sourceProvenance = [ lib.sourceTypes.binaryNativeCode ];
    platforms = [ "aarch64-darwin" ];
  };
}
