# Nix modules

Nix interpolation does not quote shell arguments: use `lib.escapeShellArg` for
values entering generated shell. Don't extract helpers for indentation alone.
Add `hey check --platform darwin|nixos` when option existence or imports
depend on the platform.
