{
  lib,
  stdenvNoCC,
  fetchFromGitHub,
  makeWrapper,
  python3,
  luajit,
  bun,
  lsof,
  procps,
}:
let
  python = python3.withPackages (ps: [ ps.psutil ]);
in
stdenvNoCC.mkDerivation {
  pname = "rex-durable";
  version = "0.2.0-unstable-2026-11-23";
  src = fetchFromGitHub {
    owner = "fazxes";
    repo = "rex-durable";
    rev = "0300f09d455e1bc398419acfa9057af2464cbe24";
    hash = "sha256-0GSYoyviIYiWzEnggQeZtLGE6uxJN3wm1uQWyfDPMIg=";
  };
  patches = [ ./patches/0001-managed-pi-and-amp-attachment.patch ];
  dontBuild = true;
  nativeBuildInputs = [ makeWrapper ];
  nativeCheckInputs = [
    python
    luajit
    bun
  ]
  ++ lib.optionals stdenvNoCC.hostPlatform.isLinux [ procps ];
  doCheck = true;
  checkPhase = ''
    runHook preCheck
    cp ${./runtime.py} runtime.py
    cp ${./test_runtime.py} test_runtime.py
    cp ${./identity.ts} identity.ts
    cp ${./identity.test.ts} identity.test.ts
    python -m unittest -v test_runtime
    bun test ./identity.test.ts
    luajit -b durable.lua /dev/null
    ${lib.optionalString stdenvNoCC.hostPlatform.isLinux "luajit test/platform.lua"}
    runHook postCheck
  '';
  installPhase = ''
    runHook preInstall
    dest="$out/share/rex-durable"
    mkdir -p "$dest" "$out/bin"
    cp durable.lua LICENSE README.md "$dest/"
    cp ${./runtime.py} "$dest/runtime.py"
    cp ${./identity.ts} "$dest/identity.ts"
    substituteInPlace "$dest/durable.lua" --replace-fail '"lsof"' '"${lsof}/bin/lsof"'
    ${lib.optionalString stdenvNoCC.hostPlatform.isLinux ''
      substituteInPlace "$dest/durable.lua" --replace-fail '"ps"' '"${procps}/bin/ps"'
    ''}
    for pair in rex-durable:run rex-durable-pi:pi rex-durable-argv:argv; do
      name="''${pair%:*}"
      action="''${pair#*:}"
      makeWrapper ${python}/bin/python "$out/bin/$name" --add-flags "$dest/runtime.py $action"
    done
    runHook postInstall
  '';
  meta = {
    description = "Opt-in exact-conversation Pi recovery in Rex, with manual Amp reattachment";
    homepage = "https://github.com/fazxes/rex-durable";
    license = lib.licenses.mit;
    platforms = lib.platforms.darwin ++ lib.platforms.linux;
    mainProgram = "rex-durable";
  };
}
