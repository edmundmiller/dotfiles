{
  lib,
  rustPlatform,
  fetchFromGitHub,
  makeWrapper,
  jujutsu,
}:
rustPlatform.buildRustPackage (finalAttrs: {
  pname = "jj-hunk";
  version = "0.4.1";

  src = fetchFromGitHub {
    owner = "laulauland";
    repo = "jj-hunk";
    rev = "v${finalAttrs.version}";
    hash = "sha256-lFuYTg6TW/Lsz4wwaaWFi37F2aGKpLwQgq40VTdDUKE=";
  };

  cargoHash = "sha256-7yCA4a2NM20o7z757lbMtyvFC+72ScTd+N7AKWCH1KU=";

  nativeCheckInputs = [ jujutsu ];

  nativeBuildInputs = [ makeWrapper ];

  postInstall = ''
    # Real binary keeps its name so terminals (Rex) show "jj-hunk", not ".jj-hunk-wrapped".
    install -Dm755 $out/bin/jj-hunk $out/libexec/jj-hunk/jj-hunk && rm $out/bin/jj-hunk
    makeWrapper $out/libexec/jj-hunk/jj-hunk $out/bin/jj-hunk --prefix PATH : ${lib.makeBinPath [ jujutsu ]}
  '';

  meta = with lib; {
    description = "Programmatic hunk selection for Jujutsu";
    homepage = "https://github.com/laulauland/jj-hunk";
    license = licenses.mit;
    maintainers = [ ];
    mainProgram = "jj-hunk";
    platforms = platforms.unix;
  };
})
