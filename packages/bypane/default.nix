{
  lib,
  buildNpmPackage,
  fetchFromGitHub,
  nodejs_24,
}:

(buildNpmPackage.override { nodejs = nodejs_24; }) {
  pname = "bypane";
  version = "0.5.0";

  src = fetchFromGitHub {
    owner = "vladzima";
    repo = "bypane";
    rev = "978e15390a0970969840cfe3d05c65a541c65683";
    hash = "sha256-2xkcsUNenDWFd/S5QZ4IZ6iotcRHaLY2Ys5j60BwzgQ=";
  };

  npmDepsHash = "sha256-gpBQFWsUYEsLd6Gq6pI4l6aR3iFyZd8Q2P+9Dw8EqxM=";
  npmDepsFetcherVersion = 2;

  doCheck = true;
  checkPhase = ''
    runHook preCheck
    npm test
    runHook postCheck
  '';

  meta = {
    description = "Interactive companion terminal pane for coding agents";
    homepage = "https://github.com/vladzima/bypane";
    license = lib.licenses.mit;
    mainProgram = "bypane";
    platforms = lib.platforms.unix;
  };
}
