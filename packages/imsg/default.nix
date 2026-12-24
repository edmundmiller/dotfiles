{
  lib,
  rustPlatform,
  fetchFromGitHub,
  protobuf,
  pkg-config,
  zlib,
}:

rustPlatform.buildRustPackage rec {
  pname = "imsg";
  version = "0.1.1";

  src = fetchFromGitHub {
    owner = "ehmo";
    repo = "imsg";
    tag = "v${version}";
    hash = "sha256-1jm1OXmMmNY6STvMVjdtwls0QvU3vIcneN4Dwv0lZAo=";
  };

  cargoHash = "sha256-9mlQKnffldsBDaMjFwzwAqHDerezBI1WCbY76uGnb6U=";
  nativeBuildInputs = [
    protobuf
    pkg-config
  ];
  buildInputs = [ zlib ];

  cargoBuildFlags = [ "--bin=imsg" ];
  cargoTestFlags = [ "--lib" ];
  postInstall = ''
    install -Dm644 LICENSE "$out/share/licenses/imsg/LICENSE"
  '';

  meta = {
    description = "Pure Rust iMessage client and CLI";
    homepage = "https://github.com/ehmo/imsg";
    license = {
      shortName = "MITNC-1.0";
      fullName = "MIT + NO CLAUDE License";
      url = "https://github.com/ehmo/imsg/blob/v${version}/LICENSE";
      free = false;
    };
    mainProgram = "imsg";
    platforms = lib.platforms.linux ++ lib.platforms.darwin;
  };
}
