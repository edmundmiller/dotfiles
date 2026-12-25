{
  lib,
  stdenvNoCC,
}:

stdenvNoCC.mkDerivation {
  pname = "pedal-meet";
  version = "0-unstable-2026-12-15";

  dontUnpack = true;

  # AppKit and ApplicationServices come from the local Xcode SDK, which nixpkgs
  # does not ship. Build locally like dji-mic-mini-receiver-mute.
  __noChroot = true;
  preferLocalBuild = true;
  allowSubstitutes = false;

  buildPhase = ''
    runHook preBuild
    export CLANG_MODULE_CACHE_PATH="$TMPDIR/clang-module-cache"
    export SWIFT_MODULECACHE_PATH="$TMPDIR/swift-module-cache"
    /usr/bin/xcrun swiftc -parse-as-library -O ${./pedal-meet.swift} -o pedal-meet
    runHook postBuild
  '';

  doCheck = true;
  checkPhase = "./pedal-meet --self-test";

  installPhase = ''
    runHook preInstall
    install -Dm755 pedal-meet "$out/bin/pedal-meet"
    runHook postInstall
  '';

  meta = {
    description = "Foot pedal F13: toggle Google Meet mute in Chrome or Helium during a call, Hex dictation otherwise";
    license = lib.licenses.mit;
    platforms = [ "aarch64-darwin" ];
    mainProgram = "pedal-meet";
  };
}
