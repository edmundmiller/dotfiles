#!/usr/bin/env bash
# Weekly prune of tool caches that otherwise only grow (uv reached 48 GB and
# Docker 32 GB on Seqeratop). Each step runs only when its tool is installed,
# and one failure never stops the rest. Tools download again whatever they need.
set -uo pipefail

age=${CACHE_PRUNE_AGE_DAYS:-30}
dry=${CACHE_PRUNE_DRY_RUN:-0}
ran=0
failed=0

step() {
  command -v "$1" >/dev/null 2>&1 || return 0
  if [[ $dry == 1 ]]; then
    printf 'would run %s\n' "$*"
    return 0
  fi
  if "$@" >/dev/null 2>&1; then
    printf 'ran %s\n' "$*"
    ran=$((ran + 1))
  else
    printf 'failed %s (exit %s)\n' "$*" "$?"
    failed=$((failed + 1))
  fi
}

# uvx MCP servers hold uv's cache lock for days, so a polite prune never gets
# it. --force only drops unreachable entries; running servers survived a test.
step uv cache prune --force
step brew cleanup --prune="$age"
step pnpm store prune
step npm cache verify
# `bun pm cache rm` refuses to run outside a project.
step rm -rf "$HOME/.bun/install/cache"
step mise prune --yes
# Only when the Docker daemon (OrbStack) is already running; never start it.
if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  step docker builder prune --force --filter "until=$((age * 24))h"
  step docker image prune --all --force --filter "until=$((age * 24))h"
fi

printf 'cache prune: %s ran, %s failed\n' "$ran" "$failed"
