{
  lib,
  stdenvNoCC,
  fetchurl,
  unzip,
}:
stdenvNoCC.mkDerivation (finalAttrs: {
  pname = "opencode-dev";
  version = "0.0.0-dev-1547";

  src = fetchurl {
    url = "https://opencode.ai/files/bin/${finalAttrs.version}/opencode-desktop-mac-arm64.zip";
    hash = "sha256-BMNxtXAmQp4Q2o88tJK/WdtCgUSwi4QzvfgnS6LyowY=";
  };

  nativeBuildInputs = [ unzip ];
  dontUnpack = true;
  # Preserve Anomaly's Developer ID signature.
  dontFixup = true;
  installPhase = ''
    runHook preInstall
    mkdir -p "$out/Applications"
    unzip -q "$src" -d "$out/Applications"
    contents="$out/Applications/OpenCode Dev.app/Contents"
    test -x "$contents/MacOS/OpenCode Dev"
    grep -Fq "<string>$version</string>" "$contents/Info.plist"
    runHook postInstall
  '';

  meta = {
    description = "OpenCode desktop dev channel for Apple Silicon";
    homepage = "https://opencode.ai";
    license = lib.licenses.mit;
    sourceProvenance = [ lib.sourceTypes.binaryNativeCode ];
    platforms = [ "aarch64-darwin" ];
  };
})
