#!/usr/bin/env zsh
# Use an existing disposable jj checkout; never initialize or snapshot the caller's worktree.
emulate -LR zsh
setopt err_exit no_unset pipe_fail
if [[ -z ${BENCH_JJ_REPO:-} ]]; then
  print -u2 'bench-jj-prompt: set BENCH_JJ_REPO to a disposable, representative jj checkout'
  exit 2
fi
command -v jj >/dev/null
jj -R "$BENCH_JJ_REPO" root >/dev/null
source "${0:A:h:h}/config/zsh/prompt.zsh"
zmodload zsh/datetime
typeset -F started=$EPOCHREALTIME
jj_status "$BENCH_JJ_REPO" >/dev/null
print -r -- "jj_prompt_lag_ms=$(( (EPOCHREALTIME - started) * 1000 ))"
