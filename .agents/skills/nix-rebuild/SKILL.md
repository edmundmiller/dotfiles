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

1. Open a pane under your own block:
   `rex split -b "$REX_BLOCK" --split=below --focus=false --json`.
2. Start the rebuild there: `rex send --submit -b BLOCK 'hey re'`.
3. Tell the user to type the password in that pane.
4. Wait for its `hey re: exit N` line with the Rex wait tool (see the `rex`
   skill's "Waiting on panes"), not by polling `rex capture`.
5. Verify the result, then close the pane with `rex block close BLOCK`.

NUC operations follow `docs/runbooks/deploy-nuc.md` through `hey nuc`;
`hey nuc-wt build` prepares isolated build evidence without activation.
Do not evaluate NUC configuration on Darwin.

After activation, check the changed runtime config/service. `hey rollback`
returns to the previous generation when rollback is requested. Edit repository
sources, not deployed store symlinks; raw rebuild commands bypass repository
command policy.
