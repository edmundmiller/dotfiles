{
  lib,
  stdenvNoCC,
  fetchurl,
  unzip,
}:
let
  inherit (stdenvNoCC.hostPlatform) system;
  version = "0.0.0-dev-288";

  # Anomaly's release service keeps every channel file at files/<sha256>/<name>,
  # so a pinned dev build stays fetchable after the channel moves on. Linux
  # takes the static musl CLI, which needs no library closure and is all the
  # release offers without a pacman or AppImage host (see the README); macOS
  # adds the Developer ID-signed app, with the CLI in its own per-arch tarball.
  cli = {
    x86_64-linux = {
      url = "https://anoma.ly/release/darkline/files/2f99285dbb3370830638b16be0bae379fb2a860b1513517590410082e0784010/darkline-${version}-linux-x64-musl.tar.gz";
      hash = "sha256-L5koXbszcIMGOLFr4LrjefsqhgsVE1F1kEEAguB4QBA=";
    };
    aarch64-linux = {
      url = "https://anoma.ly/release/darkline/files/4112d32b6c27285072ce7dda0a41ce14e661250990ee50e6c79b5e76295c2021/darkline-${version}-linux-arm64-musl.tar.gz";
      hash = "sha256-QRLTK2wnKFByzn3aCkHOFOZhJQmQ7lDmx5tedilcICE=";
    };
    x86_64-darwin = {
      url = "https://anoma.ly/release/darkline/files/18798fe3ea2f069e4ee1902e9eb4520cc8352d2594a4ea2b8382e633c975fdce/darkline-${version}-darwin-x64.tar.gz";
      hash = "sha256-GHmP4+ovBp5O4ZAunrRSDMg1LSWUpOorg4LmM8l1/c4=";
    };
    aarch64-darwin = {
      url = "https://anoma.ly/release/darkline/files/0502c7596969c921a866452535c1abd88d6acc4df3c9cac152a5d61f96a48324/darkline-${version}-darwin-arm64.tar.gz";
      hash = "sha256-BQLHWWlpySGoZkUlNcGr2I1qzE3zycrBUqXWH5akgyQ=";
    };
  };
  appZip = fetchurl {
    url = "https://anoma.ly/release/darkline/files/80b795eec940eb9ef3bfb38db48ad424072b2897cf70d425173a68c4f4f726ba/Darkline-${version}-macos-universal.zip";
    hash = "sha256-gLeV7slA657zv7ONtIrUJAcrKJfPcNQlFzpoxPT3Jro=";
  };
in
stdenvNoCC.mkDerivation {
  pname = "darkline";
  inherit version;

  src = fetchurl (cli.${system} or (throw "darkline ${version}: no release build for ${system}"));

  nativeBuildInputs = [ unzip ];
  dontUnpack = true;
  # Preserve upstream's Developer ID signature on the app and the CLI.
  dontFixup = true;

  installPhase = ''
    runHook preInstall
    tar -xzf "$src"
    install -Dm755 darkline "$out/bin/darkline"
    "$out/bin/darkline" --version >/dev/null
  ''
  + lib.optionalString stdenvNoCC.hostPlatform.isDarwin ''
    unzip -q "${appZip}" -d "$out/Applications"
  ''
  + ''
    runHook postInstall
  '';

  meta = {
    description = "Anomaly's local PDF app and its headless PDF CLI for agents (binary pin)";
    homepage = "https://anoma.ly/darkline/";
    # Upstream is MIT OR Apache-2.0; the sibling Anomaly packages pin mit.
    license = lib.licenses.mit;
    sourceProvenance = [ lib.sourceTypes.binaryNativeCode ];
    platforms = builtins.attrNames cli;
    mainProgram = "darkline";
  };
}
