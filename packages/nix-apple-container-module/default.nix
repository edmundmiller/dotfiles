{ applyPatches, inputs }:
applyPatches {
  name = "nix-apple-container-user-agents";
  src = inputs.nix-apple-container;
  patches = [ ./patches/0001-user-scoped-launch-agents.patch ];
}
