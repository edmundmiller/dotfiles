{
  lib,
  stdenvNoCC,
  fetchurl,
  writeText,
}:
let
  harness = builtins.fromJSON (builtins.readFile ./package-harness.json);
  info = writeText "HexRemote.plist" (
    lib.generators.toPlist { escape = true; } {
      CFBundleExecutable = "hex-remote";
      CFBundleIdentifier = "dev.edmundmiller.hex-remote";
      CFBundleName = "Hex Remote";
      CFBundlePackageType = "APPL";
      CFBundleVersion = "1";
      LSUIElement = true;
      NSInputMonitoringUsageDescription = "Read the DJI Mic Mini USB receiver’s link button for Hex.";
    }
  );
in
stdenvNoCC.mkDerivation {
  pname = "hex-remote";
  version = "0.3.1";
  # Only the unmodified USB reader, gesture types and Practice renderer. No HAL plug-in.
  src = fetchurl {
    name = "dji-vibe-mic-${harness.ref}.tar.gz";
    url = "https://codeload.github.com/Misakago/dji-vibe-mic/tar.gz/refs/tags/${harness.ref}";
    hash = "sha256-4ahUHj1eREIb6ue8mA2PVEf6Wepv99MYYafXQdSMgYY=";
  };
  __noChroot = true;
  preferLocalBuild = true;
  allowSubstitutes = false;
  dontFixup = true;
  buildPhase = ''
    export CLANG_MODULE_CACHE_PATH="$TMPDIR/clang-module-cache"
    export SWIFT_MODULECACHE_PATH="$TMPDIR/swift-module-cache"
    /usr/bin/xcrun swiftc -swift-version 6 -O -emit-library -static -emit-module -module-name RemoteCore \
      Sources/RemoteCore/{Gestures,Radio}.swift -o libRemoteCore.a
    # Nix already sandboxes this build. Swift cannot nest sandbox-exec for Apple's @Observable macro.
    /usr/bin/xcrun swiftc -swift-version 6 -default-isolation MainActor -parse-as-library -O \
      -Xfrontend -disable-sandbox -I . -L . -lRemoteCore Sources/MenuApp/{USB,PracticeMic}.swift \
      ${./HexControl.swift} ${./HexRemote.swift} ${./RemoteWindow.swift} -o hex-remote
  '';
  doCheck = true;
  checkPhase = ''
    /usr/bin/xcrun swiftc -swift-version 6 -default-isolation MainActor -parse-as-library \
      ${./HexControl.swift} ${./_tests/HexControlTests.swift} -o check-remote
    ./check-remote
  '';
  installPhase = ''
    contents="$out/Applications/Hex Remote.app/Contents"
    install -Dm755 hex-remote "$contents/MacOS/hex-remote"
    cp ${info} "$contents/Info.plist"
    mkdir -p "$contents/Resources"
    cp -R Resources/Practice "$contents/Resources/"
    cp LICENSE "$contents/Resources/dji-vibe-mic-LICENSE"
    echo "$out" > "$contents/Resources/nix-source"
  '';
  meta = {
    description = "Native DJI Mic Mini USB remote for Hex dictation";
    platforms = [ "aarch64-darwin" ];
    license = lib.licenses.mit;
  };
}
