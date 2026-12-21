---
name: nix-rebuild
description: Activates dotfiles on managed hosts through hey. Use to apply a requested host change, rebuild, activation, or rollback, not for source-only or read-only work.
---

# Activate Nix configuration

Source edits do not update the running host. A requested host change includes
the rebuild, activation, and service restarts needed to apply it. Do not ask
again; leave unrelated pending drift alone. Confirm the target with
`hostname` / `uname -a` and use `hey re` or
`hey rebuild` for Darwin.

Sudo availability is host-specific. When `hey re` needs a password (Seqeratop),
start it yourself; do not tell the user to run it:

1. Run the rebuild as its own pane under your block, so the pane closes when
   it exits:
   `rex split -b "$REX_BLOCK" --split=below --focus=false --json -c "$PWD" -- hey re`.
2. Tell the user to type the password in that pane.
3. Wait for its exit with `rex wait BLOCK` or Pi's `rex_terminals_waitForExit`,
   not by polling `rex capture`. The verdict is the last line of the
   `hey re: log:` file it prints.
4. Verify the result. If Rex kept the pane after a failure, close it with
   `rex block close BLOCK` once you have read the log.

NUC operations follow `docs/runbooks/deploy-nuc.md` through `hey nuc`;
`hey nuc-wt build` prepares isolated build evidence without activation.
Do not evaluate NUC configuration on Darwin.

After activation, check the changed runtime config/service. `hey rollback`
returns to the previous generation when rollback is requested. Edit repository
sources, not deployed store symlinks; raw rebuild commands bypass repository
command policy.
