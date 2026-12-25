#!/usr/bin/env bash
# Weekly prune of idle agent state: session scratch, job output, Codex evidence
# and agent worktrees. Anything touched within AGENT_PRUNE_AGE_DAYS stays, and
# commits must have a retaining ref. Git refuses dirty or locked worktrees.
set -uo pipefail
shopt -s nullglob

age=${AGENT_PRUNE_AGE_DAYS:-30}
dry=${AGENT_PRUNE_DRY_RUN:-0}
tmp_root=${AGENT_PRUNE_TMP_ROOT:-/private/tmp/claude-$(id -u)/s}
removed=0
kept=0

# True when nothing under the path changed within the retention window.
idle() {
  [[ -z "$(/usr/bin/find "$1" -mtime "-$age" -print -quit 2>/dev/null)" ]]
}

remove_dir() {
  if [[ $dry == 1 ]]; then
    printf 'would remove %s\n' "$1"
  else
    rm -rf -- "$1" && printf 'removed %s\n' "$1"
  fi
  removed=$((removed + 1))
}

remove_worktree() {
  local gitdir common out refs
  gitdir=$(git -C "$1" rev-parse --absolute-git-dir 2>/dev/null) || return 0
  # The worktree's own index and HEAD record its last checkout or staging.
  [[ -z "$(/usr/bin/find "$gitdir/index" "$gitdir/HEAD" -mtime "-$age" -print -quit 2>/dev/null)" ]] || return 0
  # A clean detached HEAD may be the only reference to unpublished commits.
  # Ignore other worktrees' HEADs and reflogs, which disappear on removal too.
  refs=$(git -C "$1" for-each-ref --format='%(refname)' --contains=HEAD refs/heads refs/remotes refs/tags 2>/dev/null) || refs=
  if [[ -z $refs ]]; then
    printf 'kept worktree %s: HEAD has no retaining branch or tag\n' "$1"
    kept=$((kept + 1))
    return 0
  fi
  if [[ $dry == 1 ]]; then
    printf 'would remove worktree %s\n' "$1"
    removed=$((removed + 1))
    return 0
  fi
  common=$(git -C "$1" rev-parse --path-format=absolute --git-common-dir)
  if out=$(git --git-dir="$common" worktree remove "$1" 2>&1); then
    printf 'removed worktree %s\n' "$1"
    removed=$((removed + 1))
  else
    printf 'kept worktree %s: %s\n' "$1" "${out%%$'\n'*}"
    kept=$((kept + 1))
  fi
}

for wt in "$HOME"/src/*/.claude/worktrees/* "$HOME"/src/*/*/.claude/worktrees/* \
  "$HOME"/src/*/*/*/.claude/worktrees/* "$HOME"/.t3/worktrees/* "$HOME"/.t3/worktrees/*/* \
  "$HOME"/.codex/worktrees/*/* "$HOME"/*/.claude/worktrees/* "$HOME"/.cursor/worktrees/*/* \
  "$HOME"/.warp-preview/worktrees/*/* "$HOME"/.omp/wt/*; do
  [[ -f $wt/.git ]] && remove_worktree "$wt"
done

for dir in "$HOME"/.claude/jobs/* "$HOME"/.codex/visualizations/* \
  "$HOME"/.codex/benchmark-evidence/* "$HOME"/.codex/private-evidence/* \
  "$tmp_root"/*; do
  [[ -d $dir ]] && idle "$dir" && remove_dir "$dir"
done

# Codex groups worktrees under numbered folders that git leaves empty.
[[ $dry == 1 ]] || /usr/bin/find "$HOME/.codex/worktrees" -mindepth 1 -maxdepth 1 -type d -empty -delete 2>/dev/null

printf 'agent prune: %s removed, %s worktrees kept for safety (age %s days)\n' "$removed" "$kept" "$age"
