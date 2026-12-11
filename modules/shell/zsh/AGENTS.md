# Zsh integration

`.zshrc`/`.zshenv` must keep sourcing the generated `extra.zshrc` and
`extra.zshenv`. Tool-specific shell behavior belongs in its config source, not
generated `extra.zshrc` or `extra.zshenv`.

Run the syntax command in `config/zsh/AGENTS.md`, then run `hey check` on
`modules/shell/zsh` and `config/zsh`. Use an interactive shell only for behavior
that syntax parsing cannot establish, such as completion or lazy loading.
