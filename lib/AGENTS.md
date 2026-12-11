# Nix helper library

Changes to discovery (`modules.nix`) affect modules, hosts, and packages.

Run `hey check lib` for helper changes. Discovery or host-assembly
(`nixos.nix`) changes also need the affected `hey check --platform <suite>`
because portable evaluation does not cover every host output.
