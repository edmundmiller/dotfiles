{
  fetchurl,
  lib,
  stdenvNoCC,
}:
let
  version = "0.6.2";
  # The source needs Go 1.27.5; nixpkgs only has 1.27rc1, so use the release
  # binary. The hash matches the release's signed checksums.txt.
  sources = {
    aarch64-darwin = {
      archive = "slack-rex_v${version}_darwin_arm64.tar.gz";
      hash = "sha256-gnpCDOdPOt99dTNSDB31i2BHKBJmYHXtJlHXLGxBjEY=";
    };
  };
  source =
    sources.${stdenvNoCC.hostPlatform.system}
      or (throw "slack-rex: unsupported system ${stdenvNoCC.hostPlatform.system}");
in
stdenvNoCC.mkDerivation {
  pname = "slack-rex";
  inherit version;

  src = fetchurl {
    url = "https://github.com/kvkenyon/slack-rex/releases/download/v${version}/${source.archive}";
    inherit (source) hash;
  };
  # Rex plugin from the same tag; `slack-rex rex-install` would write it into ~/.config/rex.
  rexPlugin = fetchurl {
    url = "https://raw.githubusercontent.com/kvkenyon/slack-rex/v${version}/lua/slack.lua";
    hash = "sha256-aOkuFsxv6+BAbC/uIUKIAjS78E+wXZtCs5bfmzWJpdA=";
  };

  sourceRoot = ".";
  dontStrip = true;

  installPhase = ''
    runHook preInstall
    install -Dm755 slack-rex "$out/bin/slack-rex"
    install -Dm644 "$rexPlugin" "$out/share/slack-rex/slack.lua"
    runHook postInstall
  '';

  meta = {
    description = "Terminal Slack client and agent bridge with Rex integration";
    homepage = "https://github.com/kvkenyon/slack-rex";
    license = lib.licenses.mit;
    mainProgram = "slack-rex";
    platforms = builtins.attrNames sources;
    sourceProvenance = [ lib.sourceTypes.binaryNativeCode ];
  };
}
