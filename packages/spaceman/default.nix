{
  lib,
  stdenvNoCC,
  fetchurl,
  unzip,
}:
stdenvNoCC.mkDerivation {
  pname = "spaceman";
  version = "0.4.0-beta.1";

  # The Homebrew cask named spaceman is an unrelated menu-bar app.
  # Anomaly publishes Blood builds in /release/spaceman/desktop/beta.json.
  src = fetchurl {
    url = "https://anoma.ly/release/spaceman/files/3d8e31969d7d0636169175770b38f8299cab3178a1de2dc35ab1e94e37006fc9/Spaceman.zip";
    hash = "sha256-PY4xlp19BjYWkXV3Czj4KZyrMXih3i3DWrHpTjcAb8k=";
  };

  nativeBuildInputs = [ unzip ];
  dontUnpack = true;
  # Preserve the upstream Developer ID signature.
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
