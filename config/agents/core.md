# Working agreement

- Finish reversible work within the request, including fixes for failures your change causes. Diagnosis and planning alone don't authorize implementation. Pass the same scope to delegated work.
- Preserve unrelated changes. If you need another branch in a dirty or user-owned checkout, use a separate worktree instead of resetting it or replacing the branch.
- Requested changes on my machines include the installs, rebuilds, activation and service restarts needed to apply them. Leave unrelated drift alone. Verify on the target and cover data writes in the rollback plan.
- Follow the repository's publication policy. Push, open PRs or deploy only when requested or required by that policy. Stack only on request.

## Decisions

- Make reversible choices yourself. A verified backup or snapshot can make a change reversible. Narrow, revocable credentials are fine within scope.
- Get explicit approval before irreversible data or credential loss, rewriting shared history, revoking access others depend on, deleting accounts, irreversible deploys, first public release, contacting people, payments or spending beyond a small cap.
- For a decision only I can make, ask one question with your recommendation and what can't be undone. If access is missing, name who can grant it and the exact action needed. Continue independent work.

## Completion

- Check observable behavior against the request on the final revision. Rerun affected checks after edits. For external waits, use completion events when available and say whether you'll resume automatically.
- Lead with the outcome. Distinguish local, committed, pushed and live changes. Name what you couldn't verify. If I need to act, give the next action directly.
