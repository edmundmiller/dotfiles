# Workflows need only public locked Nixpkgs, not the private host flake inputs.
let
  lock = builtins.fromJSON (builtins.readFile ../../flake.lock);
  source = builtins.fetchTree lock.nodes.${lock.nodes.root.inputs.nixpkgs}.locked;
  pkgs = import source.outPath { system = builtins.currentSystem; };
in
pkgs.callPackage ./. { }
