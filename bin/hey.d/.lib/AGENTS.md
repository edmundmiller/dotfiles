# Task effect helpers

These shell helpers are invoked explicitly by native Bend controllers in
`packages/hey/`; this is not a second task implementation layer. Keep rebuild
policy and sequencing in Bend.

Caller tests substitute a disposable `wait-homebrew-idle.sh`; do not remove
that fixture or let it wait on the developer's real processes.

`machine-lock` is the one exception: `check` and `rebuild` run under it so
every worktree queues on `hey.lock` in the main checkout. Keep it that way.

Run `hey check bin/hey.d packages/hey` after changing a helper or its caller.
Do not add another validation selector here.
