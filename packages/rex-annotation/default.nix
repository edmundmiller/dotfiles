{
  lib,
  stdenvNoCC,
  fetchFromGitHub,
  neovim-unwrapped,
  nodejs,
}:
stdenvNoCC.mkDerivation {
  pname = "rex-annotation";
  version = "0.2.18";
  src = fetchFromGitHub {
    owner = "arrokh";
    repo = "rex-annotation";
    rev = "044963fdfa7f735204a6d5a3e50a63f3330a1375";
    hash = "sha256-chWvLkPg9fJQ9VEgD1Wb4E91m3SYvRGrDaD9LYR2WFc=";
  };

  # The original pane can be a worker. Only the recorded head may route feedback.
  patches = [ ./patches/0001-copy-only.patch ];
  dontBuild = true;
  nativeCheckInputs = [
    neovim-unwrapped
    nodejs
  ];
  doCheck = true;
  checkPhase = ''
    runHook preCheck
    export HOME="$TMPDIR"
    nvim --headless -u NONE -i NONE -n -l ${./test-copy.lua} "$PWD"
    node --test integrations/pi/test/*.test.mjs
    runHook postCheck
  '';
  installPhase = ''
    runHook preInstall
    dest="$out/share/rex-annotation"
    mkdir -p "$dest/integrations/pi"
    cp -r rex package.json LICENSE "$dest/"
    cp integrations/*.py "$dest/integrations/"
    cp -r integrations/pi/{bridge.js,extensions,package.json} "$dest/integrations/pi/"
    runHook postInstall
  '';
  meta = {
    description = "Copy-only Neovim annotations for Rex agent replies";
    homepage = "https://github.com/arrokh/rex-annotation";
    license = lib.licenses.mit;
    platforms = lib.platforms.unix;
  };
}
