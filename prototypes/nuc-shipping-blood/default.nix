# Unswitched runtime. Building this package does not evaluate any host.
{
  pkgs ? import (builtins.getFlake (toString ../..)).inputs.nixpkgs {
    overlays = [ ];
    config = { };
  },
  loopbackTest ? false,
}:
let
  inherit (pkgs) lib;
  inherit (import ../hey-blood { inherit pkgs; }) blood;
  sources = lib.fileset.unions (
    map (name: ./. + "/${name}") (
      builtins.filter (name: lib.hasSuffix ".blood" name && !lib.hasSuffix "_tests.blood" name) (
        builtins.attrNames (builtins.readDir ./.)
      )
    )
    ++ [ ./receipt_posix.c ]
  );
in
pkgs.stdenvNoCC.mkDerivation {
  pname = "nuc-shipping-blood";
  version = "0.1.0";
  src = lib.fileset.toSource {
    root = ./.;
    fileset = sources;
  };
  nativeBuildInputs = [
    blood
    pkgs.clang
  ];
  dontConfigure = true;
  buildPhase = ''
    runHook preBuild
    substituteInPlace package.blood --replace-fail 'test_deps: [Dep { name: "verify", source: .Blood }]' 'test_deps: []'
    ${lib.optionalString (!loopbackTest) ''
      substituteInPlace main.blood --replace-fail 'NUC_LOOPBACK_BUILD: bool = true' 'NUC_LOOPBACK_BUILD: bool = false'
    ''}
    substituteInPlace runtime_http.blood \
      --replace-fail /__nuc_curl_unprovisioned ${lib.getExe pkgs.curl} \
      --replace-fail /__nuc_ca_unprovisioned ${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt
    substituteInPlace runtime_repair.blood --replace-fail /bin/bash ${lib.getExe pkgs.bash}
    export HOME="$TMPDIR/home"
    mkdir -p "$HOME"
    blood build -o nuc-runtime
    runHook postBuild
  '';
  installPhase = ''
    runHook preInstall
    mkdir -p "$out/bin"
    install -m755 nuc-runtime "$out/bin/nuc-runtime"
    runHook postInstall
  '';
  meta.mainProgram = "nuc-runtime";
}
