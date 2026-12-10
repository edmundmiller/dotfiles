---
name: hey-rebuilds
description: Runs `hey re` and other dotfiles rebuilds safely in a supervised terminal. Use before running `hey re`, `hey rebuild`, `hey switch`, `hey boot`, or `hey build`, or when diagnosing a failed rebuild.
---

# Running `hey` rebuilds

The requested host change authorizes its rebuild and activation; do not ask
again. Leave unrelated pending drift alone. `hey re` can run long and may
need a TTY for sudo. Piping its output can hide its exit status unless captured.

- Activate only from the main checkout (`~/.config/dotfiles`). From an agent
  worktree `hey re` refuses: land commits on main, then ask the operator to
  update the main checkout and rebuild there. `hey re build` works anywhere.
- `hey re` and `hey check` share one machine lock. `hey: waiting for ...` names
  the run ahead of you; wait for it, never start a second copy or bypass it.
- Never run `hey re` through the bash tool.
- Run it as a supervised PTY process in the current terminal session. When Rex
  or Herdr already hosts you, use it; never launch a nested one.
- Read output and answer prompts through that process.
- In Rex, let a successful pane close itself and keep a failed one open. Omit
  `--keep-open` and wrap the command; `rex wait BLOCK --json` reports
  `{"exit_code":0}` once a successful pane is gone, and a failed pane prints the
  marker below and stays at a shell for `rex capture`. Close it yourself with
  `rex block close` after you have read it.

  ```sh
  rex split -s "$REX_SESSION" -b "$REX_BLOCK" --split=right --focus=false \
    --label "hey re" -c "$checkout" --json -- sh -c \
    'hey re; s=$?; [ "$s" -eq 0 ] && exit 0; printf "\nhey re failed (exit %s); pane kept open.\n" "$s"; exec "${SHELL:-/bin/zsh}" -l'
  ```

- If sudo needs a password you cannot supply, provide the attached prompt and
  state exactly what the user needs to enter in one line. Never put it in chat.
- Never claim a rebuild succeeded without `hey`'s own unpiped exit status.
- `hey re` exits 1 after a successful switch when activation could not place
  files ("would be clobbered", "Moving ... failed!", "Permission denied"): the
  change is not live, and rerunning unchanged fails the same way. Steps that
  print `: skipped; ` are listed at the end without failing the rebuild.
- Nix failure output is a cascade; `Reason: 1 dependency failed.` is noise.
  Diagnose from the first failing derivation, not the tail.
