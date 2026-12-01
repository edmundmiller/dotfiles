{
  lib,
  stdenvNoCC,
  fetchurl,
  unzip,
}:
stdenvNoCC.mkDerivation {
  pname = "spaceman";
  version = "0.0.0-dev-354";

  # The Homebrew cask named spaceman is an unrelated menu-bar app.
  # Pin the installed dev build so the shared Labs/Hyper config stays supported.
  src = fetchurl {
    url = "https://anoma.ly/release/spaceman/files/f6421873597fde9e34f142b824aadce09290683ed7ebe70b20de5fa8534f4174/Spaceman.zip";
    hash = "sha256-9kIYc1l/3p408UK4JKrc4JKQaD7X6+cLIN5fqFNPQXQ=";
  };

  nativeBuildInputs = [ unzip ];
  dontUnpack = true;
  # Preserve the upstream Developer ID signature, including Sparkle helpers.
  dontFixup = true;

  installPhase = ''
    runHook preInstall
    mkdir -p "$out/Applications" "$out/bin"
    unzip -q "$src" -d "$out/Applications"
    ln -s "$out/Applications/Spaceman.app/Contents/MacOS/spaceman" "$out/bin/spaceman"
    runHook postInstall
  '';

  meta = {
    description = "Anomaly's tiling window manager for macOS";
    homepage = "https://anoma.ly/spaceman/";
    license = lib.licenses.mit;
    sourceProvenance = [ lib.sourceTypes.binaryNativeCode ];
    platforms = [ "aarch64-darwin" ];
    mainProgram = "spaceman";
  };
}
