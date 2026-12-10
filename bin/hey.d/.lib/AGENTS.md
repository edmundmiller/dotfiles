# Task effect helpers

This hidden directory is excluded from mise task discovery. Its shell helpers
are invoked explicitly by native Bend controllers in `packages/hey/`; it is not
a second task implementation layer.

`wait-homebrew-idle.sh` performs the Homebrew process wait used by
`packages/hey/system-rebuild.bend`. Keep rebuild policy and sequencing in Bend.
Caller tests substitute a disposable wait helper, so do not remove that fixture
or let it wait on the developer's real processes.

`machine-lock` is the one exception: the `check` and `rebuild` task scripts run
their work under it so every worktree queues on `hey.lock` in the main checkout.

Run `hey check bin/hey.d packages/hey` after changing a helper or its caller.
Requested host changes include their activation. Do not add Nushell fallbacks or
another validation selector here.
