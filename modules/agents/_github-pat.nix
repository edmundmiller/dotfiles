# Shell snippet for agent launchers (makeWrapper --run): resolve GITHUB_PAT
# from the gh CLI only when an agent starts. Login shells must not run
# `gh auth token`: a locked or prompting keychain blocks it for ~2 minutes,
# and Codex runs every tool command as `zsh -lc`.
{ lib, pkgs }:
''
  if [ -z "''${GITHUB_PAT-}" ]; then
    GITHUB_PAT="$(${lib.getExe' pkgs.coreutils "timeout"} 5 ${lib.getExe pkgs.gh} auth token 2>/dev/null)" || GITHUB_PAT=""
    if [ -n "$GITHUB_PAT" ]; then export GITHUB_PAT; else unset GITHUB_PAT; fi
  fi
''
