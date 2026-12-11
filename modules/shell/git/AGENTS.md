# Git integration

GitHub CLI's `config.yml` is a one-time seed: editing it does not change
existing hosts, because gh owns the file after the first activation.

Run `hey check modules/shell/git config/git config/gh-dash` for affected wiring.
Use a disposable repository for alias or signing behavior; do not mutate global
Git or gh state merely to verify generated configuration.
