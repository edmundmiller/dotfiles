{
  coreutils,
  ffmpeg-headless,
  flock,
  gawk,
  git,
  gnugrep,
  gnused,
  jq,
  pkgs,
  rsync,
  sqlite,
  writeShellApplication,
}:
let
  inherit (import ../../prototypes/hey-blood { inherit pkgs; }) blood;
  model = pkgs.fetchurl {
    url = "https://huggingface.co/handy-computer/cohere-transcribe-2.0-gguf/resolve/c5ee570b152bafdede71a08da15a10526d889209/cohere-transcribe-2.0-Q8_0.gguf";
    hash = "sha256-VUHt8pbRwurHKqKZ1lOtdQ3BFhyJhuGj31YMPxUH2co=";
  };
  runner = pkgs.runCommand "voice-memos-runner" { nativeBuildInputs = [ blood ]; } ''
    export HOME="$TMPDIR"
    cp ${./package.blood} package.blood
    cp ${./memos.blood} memos.blood
    blood build memos.main -o "$out"
  '';
in
writeShellApplication {
  name = "voice-memos-to-vault";
  # gawk is for the vault's publish-vault-mutation.sh.
  runtimeInputs = [
    coreutils
    ffmpeg-headless
    flock
    gawk
    git
    gnugrep
    gnused
    jq
    rsync
    sqlite
  ];
  text = ''
    blood_runner=${runner}
    hex_model=${model}
  ''
  + builtins.readFile ./voice-memos-to-vault;
}
