{
  lib,
  buildGoModule,
  fetchFromGitHub,
  git,
}:
buildGoModule {
  pname = "rex-stack-github";
  version = "0.1.0-unstable-2026-12-11";
  src = fetchFromGitHub {
    owner = "tornikegomareli";
    repo = "rex-stack";
    rev = "b3d7dd666ee68279a9f010643e491dcaa573b728";
    hash = "sha256-tpPIlVsZlHXNmVcv9dEL0HM04sQELbIXSE2RbcyhhTU=";
  };
  vendorHash = "sha256-aUxctUigp0fF5wLjrLxjpA3JOSKdhthS73uNdCobHHM=";
  patches = [
    ./patches/0001-inspection-only.patch
    ./patches/0002-github-commands-only.patch
  ];
  subPackages = [ "cmd/rexstack" ];
  nativeCheckInputs = [ git ];
  checkPhase = ''
    runHook preCheck
    go test ./internal/prs
    runHook postCheck
  '';
  postInstall = ''
    mkdir -p "$out/share/rexstack"
    cp rex/lua/rexstack/{github,util}.lua "$out/share/rexstack/"
  '';
  meta = {
    description = "GitHub PR and issue inspection pane for Rex";
    homepage = "https://github.com/tornikegomareli/rex-stack/tree/main/github";
    license = lib.licenses.mit;
    platforms = lib.platforms.darwin;
  };
}
