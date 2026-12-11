# Nix modules

Modules declare `modules.<category>.<name>` options and wire configuration;
dotfile content belongs in `config/`. The `nix-platform-specific-options`
skill explains platform evaluation pitfalls.

Use `lib.escapeShellArg` / `escapeShellArgs` for values entering generated
shell syntax. Nix interpolation does not quote shell arguments. Keep
declarative option/action nesting unless extracting shared behavior or a
shared invariant; indentation alone is not a reason to introduce a helper.

Run `hey check modules/<category>` for the changed scope. Add
`hey check --platform darwin` or `--platform nixos` when option existence,
imports, or generated host configuration depends on that platform.
