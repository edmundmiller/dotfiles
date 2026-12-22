#!/usr/bin/env bash
set -euo pipefail
# Retain a refusal for callers pinned before the ownership migration.
echo "HA configuration belongs to Family Ops Alchemy; dotfiles HA reload is retired" >&2
exit 1
