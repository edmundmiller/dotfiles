{
  writeShellApplication,
  coreutils,
  gitMinimal,
  gnused,
  gh,
  jq,
}:
writeShellApplication {
  name = "nuc-rollout";
  runtimeInputs = [
    coreutils
    gitMinimal
    gnused
    gh
    jq
  ];
  text = builtins.readFile ../../bin/nuc-rollout;
}
