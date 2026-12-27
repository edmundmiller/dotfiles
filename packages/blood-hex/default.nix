{
  stdenvNoCC,
  fetchurl,
  unzip,
}:
stdenvNoCC.mkDerivation {
  pname = "blood-hex";
  version = "4.0.0-beta.7";

  # anomalyco/hex release run 52141869781, fa1d89a98415 (includes #4520).
  src = fetchurl {
    url = "https://anoma.ly/release/hex/files/56cbd2e4d69d32274c4eaec065603eee3f02c8c30ac7b8bf84e62ec811caa66d/Hex.zip";
    hash = "sha256-VsvS5NadMidMTq7AZWA+7j8CyMMKx7i/hOYuyBHKpm0=";
  };
  nativeBuildInputs = [ unzip ];
  dontUnpack = true;
  dontFixup = true;
  installPhase = ''
    mkdir -p "$out/Applications" "$out/bin"
    unzip -q "$src" 'Hex.app/*' -d "$out/Applications"
    macos="$out/Applications/Hex.app/Contents/MacOS"
    test "$(readlink "$macos/hex")" = blood-hex
    test -x "$macos/blood-hex"
    ln -s "$macos/hex" "$out/bin/hex"
  '';
  meta = {
    description = "Blood Hex dictation for Apple silicon";
    platforms = [ "aarch64-darwin" ];
    mainProgram = "hex";
  };
}
