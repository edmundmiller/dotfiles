{
  lib,
  stdenv,
  fetchurl,
  autoPatchelfHook,
}:
let
  # Pieces from https://dl.earendil.com/pi-roam/stable/manifest.json.
  build = "202612251826";
  version = "1.12.0";
  piece =
    file: hash:
    fetchurl {
      url = "https://dl.earendil.com/pi-roam/stable/files/${file}.tar.gz";
      inherit hash;
    };
in
stdenv.mkDerivation {
  pname = "pi-roam-server";
  version = "${version}-${build}";
  src = piece "pi-roam-${build}" "sha256-tpoNGNhXdlMx3YtADPGiAruUoZi/QPevSfEzmAGEbQk=";
  node = piece "node-v26.15.1-esbuild-0.28.2-linux-x64-atomic-5d56a4356945d72d0279f4c3" "sha256-XVakNWlF1y0CefTDY5EDo5PdfRl1C92wAzI54ppUyL8=";
  machine = piece "pi-env-${version}-build.${build}-linux-x64" "sha256-UJDtl3qz8ZBIpnVF7awYi1dK8/dNPi0D7uAsHkX6lx0=";
  nativeBuildInputs = [ autoPatchelfHook ];
  buildInputs = [ stdenv.cc.cc.lib ];
  dontUnpack = true;
  dontStrip = true;
  installPhase = ''
    runHook preInstall
    # The upstream launcher resolves these siblings relative to its real path.
    mkdir -p "$out/bin" "$out/libexec/roam/"{node,pi-env}
    tar -xzf "$src" -C "$out/libexec/roam"
    tar -xzf "$node" -C "$out/libexec/roam/node"
    tar -xzf "$machine" -C "$out/libexec/roam/pi-env"
    ln -s ../libexec/roam/bin/pi-roam "$out/bin/pi-roam"
    runHook postInstall
  '';
  meta = {
    description = "Pi Roam headless workspace server";
    homepage = "https://pi.dev/roam";
    license = lib.licenses.unfree;
    sourceProvenance = [ lib.sourceTypes.binaryNativeCode ];
    platforms = [ "x86_64-linux" ];
    mainProgram = "pi-roam";
  };
}
