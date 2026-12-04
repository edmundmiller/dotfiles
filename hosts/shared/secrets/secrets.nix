let
  hostKeys = import ./host-keys.nix;
  mactraitor = hostKeys."MacTraitor-Pro";
  seqeratop = hostKeys."Seqeratop";
  inherit (hostKeys) nuc meshify;
in
{
  "wakatime-api-key.age".publicKeys = [
    mactraitor
    seqeratop
    nuc
  ];

  "anthropic-api-key.age".publicKeys = [
    mactraitor
    nuc
  ];

  "agent-traces-r2-write-token.age".publicKeys = [ mactraitor ];

  "agent-traces-r2-read-token.age".publicKeys = [ mactraitor ];

  # Hex dictation vocabulary; modules/desktop/apps/hex.nix `vocabularySecrets`.
  "hex-vocabulary-personal.age".publicKeys = [
    mactraitor
    seqeratop
    meshify
  ];

  # Phone export supplements the original personal vocabulary without replacing it.
  "hex-words-personal.age".publicKeys = [
    mactraitor
    seqeratop
    meshify
  ];

  # Work terms never decrypt on the personal Mac.
  "hex-vocabulary-work.age".publicKeys = [ seqeratop ];
}
