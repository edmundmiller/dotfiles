# Shell modules

System-wide aliases belong in the owning module's `environment.shellAliases`.
Interactive tool aliases/functions belong in `config/<tool>/aliases.zsh`, not
in the zsh module.

Run `hey check modules/shell config/<tool>` for module and source changes, and
add the tool's scoped syntax or behavior check.
