# Amoxide integration

`config/*/aliases.zsh` owns global interactive aliases and functions. Amoxide
initializes later through `rcInit` and can shadow their richer behavior,
especially `gp`, `jd`, `js`, `ja`, and `gl`. Do not mirror zsh aliases into it.

Use Amoxide for trusted project `.aliases`, optional profiles, and simple
portable commands; the `amoxide-project-aliases` skill covers syntax.

`security.toml` holds machine-local trust decisions and stays Amoxide-managed,
not declarative. Test project aliases in a trusted disposable directory; do not
copy or overwrite the user's `security.toml` during verification.

Run `hey check modules/shell/amoxide config/amoxide` for integration changes.
