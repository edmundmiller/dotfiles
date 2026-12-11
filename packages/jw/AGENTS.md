# jw

Keep `--json` output unstyled (no gum). Counters use `$((var + 1))`, not
`((var++))`, which returns failure under `set -e` when the value starts at zero.

Exercise workspace creation/removal in a disposable repository, not live work.

Run `hey check packages/jw` for script and packaging changes. Cover both human
output and `--json`; use an asymmetric multi-workspace fixture so a command that
accidentally operates on the current workspace fails the test.
