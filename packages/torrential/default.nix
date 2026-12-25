{
  lib,
  stdenvNoCC,
  fetchurl,
}:

let
  version = "0.9.0";
  # Upstream's flake ships no package: its Blood toolchain comes from a curl
  # installer, so use the static release binary its install script fetches.
  targets = {
    x86_64-linux = {
      triple = "x86_64-unknown-linux-musl";
      hash = "sha256-hB1U/EmFwxvyMuhrDLyl+9oldQrrQQTVuFbZZSFCuX0=";
    };
    aarch64-linux = {
      triple = "aarch64-unknown-linux-musl";
      hash = "sha256-XWvMHkUG9JY2HSMBpa6gUU2GtS4NWNt5DpW/C0G8rys=";
    };
    aarch64-darwin = {
      triple = "aarch64-apple-darwin";
      hash = "sha256-WxYlAKSb9lBKUhMMD13cMMj38B9cnD2BkCYgURb+E+c=";
    };
  };
  target =
    targets.${stdenvNoCC.hostPlatform.system}
      or (throw "torrential has no release for ${stdenvNoCC.hostPlatform.system}");
in
stdenvNoCC.mkDerivation {
  pname = "torrential";
  inherit version;

  src = fetchurl {
    url = "https://github.com/nexxeln/torrential/releases/download/v${version}/torrential-${target.triple}.tar.gz";
    inherit (target) hash;
  };
  sourceRoot = ".";

  installPhase = ''
    runHook preInstall
    install -Dm755 torrential "$out/bin/torrential"
    install -Dm644 -t "$out/share/doc/torrential" LICENSE THIRD-PARTY-NOTICES
    runHook postInstall
  '';

  doInstallCheck = true;
  installCheckPhase = ''
    "$out/bin/torrential" --version | grep -F ${lib.escapeShellArg version}
  '';

  meta = {
    description = "Search for a film or show and watch it while it downloads";
    homepage = "https://github.com/nexxeln/torrential";
    license = lib.licenses.mit;
    mainProgram = "torrential";
    platforms = builtins.attrNames targets;
    sourceProvenance = [ lib.sourceTypes.binaryNativeCode ];
  };
}
