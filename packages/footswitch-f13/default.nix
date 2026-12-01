{
  lib,
  python3,
  stdenvNoCC,
}:
let
  python = python3.withPackages (ps: [ ps.hidapi ]);
in
stdenvNoCC.mkDerivation {
  pname = "footswitch-f13";
  version = "0.1.0";
  src = ./.;
  dontConfigure = true;
  dontBuild = true;
  doCheck = true;
  checkPhase = ''
    ${python}/bin/python -m unittest discover -s tests -v
  '';
  installPhase = ''
    runHook preInstall
    install -Dm755 footswitch-f13.py "$out/bin/footswitch-f13"
    substituteInPlace "$out/bin/footswitch-f13" \
      --replace-fail '#!/usr/bin/env python3' '#!${python}/bin/python'
    install -Dm644 70-footswitch-f13.rules "$out/lib/udev/rules.d/70-footswitch-f13.rules"
    runHook postInstall
  '';
  meta = {
    description = "Program the PCsensor 3553:b001 single foot pedal to F13";
    license = lib.licenses.mit;
    mainProgram = "footswitch-f13";
    platforms = lib.platforms.linux ++ lib.platforms.darwin;
  };
}
