#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 1 ]]; then
  echo 'Usage: rex-image IMAGE (SVG, PNG, or another Chafa-supported image)' >&2
  exit 2
fi
if [[ -z ${REX_SESSION:-} || -z ${REX_BLOCK:-} ]]; then
  echo 'rex-image: run inside the Rex pane that should anchor the image split.' >&2
  exit 2
fi
if [[ ! -f $1 || ! -r $1 ]]; then
  echo 'rex-image: IMAGE must be a readable local file on the Rex server host.' >&2
  exit 2
fi

# Resolve before Rex changes the child working directory. Keep paths as arguments,
# never shell source, and pass the renderer's absolute path to the new terminal.
image=$(realpath -- "$1")
renderer=$(command -v chafa)
exec rex run --session "$REX_SESSION" --block "$REX_BLOCK" \
  --split=right --focus=false --keep-open --shell=none --json \
  -- "$renderer" --format=kitty --passthrough=none --animate=off -- "$image"
