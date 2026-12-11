# Zsh startup

Preserve `.zshrc` startup order: Powerlevel10k instant prompt → essential XDG
defaults/helpers → `config.zsh` → Antidote/static bundle → `.p10k.zsh` →
interactive keybindings/completion/generated rc/local hooks.

`.zshenv` owns noninteractive environment and PATH ordering. Tool-specific
environment/PATH belongs in `config/<tool>/env.zsh`; aliases, completion, and
lazy interactive initialization belong in `config/<tool>/aliases.zsh`.
Machine-local state belongs in untracked `local.zshrc`, not installer edits or
literal user home paths in managed sources.

Syntax check startup changes, invoking Zsh once per file (extra filenames are
script arguments, not additional checks):

```sh
for file in config/zsh/.zshrc config/zsh/.zshenv config/zsh/config.zsh \
  config/*/env.zsh config/*/aliases.zsh; do
  zsh -n "$file" || exit 1
done
```

Syntax checking does not cover ordering or latency; use an interactive shell for
startup behavior. When a change can affect startup cost, benchmark with
`hey zbench --iters 1` and the `zbench` skill.
