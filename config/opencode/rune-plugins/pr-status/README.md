# PR status (OpenCode Rune plugin)

Shows, per session, whether its PR merged and whether its commits reached
the remote default branch.

- **Header pill** on each session: `PR #12 open`, `PR #12 merged`,
  `PR #12 → base` (merged elsewhere), `PR #12 closed`, `On main`,
  or `3 not on main`. A PR pill opens the PR; a git pill rechecks.
- **Sidebar section** "Shipping": open tabs that have a status.
- **Command**: "PR status: Recheck this session".

## Where the PR comes from

First match wins:

1. `metadata.pr` on the session (`PATCH /api/session/{id}` with
   `{"metadata": {"pr": "owner/repo#123"}}` or a PR URL).
2. The PR for the session folder's current branch (`gh pr view`).
3. The newest GitHub PR link in the session's messages.
   Any linked PR counts, including ones only mentioned.

## "On main"

Commits on `HEAD` since the session started, compared by patch with
`origin/HEAD` (so rebased commits count as landed). This uses the last
fetch or push; nothing is fetched. A merged PR hides the git pill.

## Install and check

Deployed by `modules/agents/opencode` to
`~/Library/Application Support/rune-opencode/plugins/pr-status/`.

- Try a change without deploying:
  `opencode-desktop --plugin-dir config/opencode/rune-plugins/pr-status`
- Logic tests: `status.js` is pure; host services are used only in `init.js`.
