{
  stdenvNoCC,
  fetchurl,
  unzip,
}:
stdenvNoCC.mkDerivation {
  pname = "blood-hex";
  version = "4.0.0-beta.25";

  # anomalyco/hex release run 52562110134, 4385540cda63 (build 2364).
  src = fetchurl {
    url = "https://anoma.ly/release/hex/files/386d2472895ab53c2fefc9e7a1918fa7db7aa5256ffb2627767bdac831d29bb5/Hex.zip";
    hash = "sha256-OG0kcolatTwv78nnoZGPp9t6pSVv+yYndnvayDHSm7U=";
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
