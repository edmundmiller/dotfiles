# Agent modules

`pi-runtime-drift` only warns about mutable state; repair only when
authorized. Changes to shared installation or discovery in `default.nix`
need checks for every affected runtime, not one runtime's test.
