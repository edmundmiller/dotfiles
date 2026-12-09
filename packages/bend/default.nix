{
  lib,
  stdenvNoCC,
  fetchFromGitHub,
  autoPatchelfHook,
  makeWrapper,
  bun,
  clang,
  python3,
  util-linux,
  flock,
}:
stdenvNoCC.mkDerivation (finalAttrs: {
  pname = "bend";
  version = "2.0.40";
  src = fetchFromGitHub {
    owner = "bendlang";
    repo = "bend";
    tag = "v${finalAttrs.version}";
    hash = "sha256-hGPyUjz5FcapGK/XsXmGzGCuKeNH+Ng6SwJb5qm45Vs=";
  };
  patches = [ ./patches/0001-release-temporary-compiler-trees.patch ];
  nativeBuildInputs = [
    bun
    makeWrapper
  ]
  ++ lib.optionals stdenvNoCC.hostPlatform.isLinux [ autoPatchelfHook ];
  nativeCheckInputs = [
    clang
    python3
  ]
  ++ lib.optionals stdenvNoCC.hostPlatform.isLinux [ util-linux ]
  ++ lib.optionals stdenvNoCC.hostPlatform.isDarwin [ flock ];
  dontStrip = true;
  doCheck = true;

  buildPhase = ''
    runHook preBuild
    mkdir -p bin
    bun build --compile --compile-exec-argv=--smol bend2/main.ts --outfile bin/bend
    ${lib.optionalString stdenvNoCC.hostPlatform.isDarwin ''
      # Bun's compiled executable can retain an invalid linker signature.
      /usr/bin/codesign --force --sign - bin/bend
      /usr/bin/codesign --verify --strict bin/bend
    ''}
    runHook postBuild
  '';

  checkPhase = ''
    runHook preCheck
    bun tools/check-codegen.ts "$PWD/bin/bend"
    BEND_MEMORY_LIMIT_SCRIPT=${./memory-limit.sh} python3 -B ${./test_memory_limit.py}
    runHook postCheck
  '';

  installPhase = ''
    runHook preInstall
    mkdir -p "$out"
    cp -R bin bend2 guide "$out/"
    # Real binary keeps its name so terminals (Rex) show "bend", not ".bend-wrapped".
    # It finds bend2 at dirname(execPath)/../bend2, so it must stay one level below $out.
    mkdir -p "$out/libexec"
    mv "$out/bin/bend" "$out/libexec/bend"
    makeWrapper "$out/libexec/bend" "$out/bin/bend" \
      --set BEND_NO_TELEMETRY 1 \
      --prefix PATH : ${lib.makeBinPath [ clang ]} \
      ${lib.optionalString stdenvNoCC.hostPlatform.isLinux ''--run "bend_compiler=\"$out/libexec/bend\"; bend_flock=\"${util-linux}/bin/flock\""''} \
      ${lib.optionalString stdenvNoCC.hostPlatform.isDarwin ''--run "bend_compiler=\"$out/libexec/bend\"; bend_flock=\"${flock}/bin/flock\"; bend_serialize=1"''} \
      --run ${lib.escapeShellArg (builtins.readFile ./memory-limit.sh)}
    runHook postInstall
  '';

  meta = {
    description = "Bend compiler with dependent types and parallel evaluation";
    homepage = "https://bend-lang.com";
    license = lib.licenses.asl20;
    mainProgram = "bend";
    platforms = [
      "x86_64-linux"
      "aarch64-darwin"
    ];
  };
})
