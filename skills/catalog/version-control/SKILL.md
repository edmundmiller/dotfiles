---
name: version-control
description: Routes Git, jj, and GitHub PR work to Edmund's house style. Use before committing or rewriting history, writing PRs, restacking PRs, partial reverts, jj workspace or history work, or other version-control mutations.
---

# Version control

## Start

Run `jj root --ignore-working-copy`. When it succeeds, the repo is jj: follow
[jj](references/jj.md) for every mutation below. Otherwise use Git.

When the target repo is not the session's own checkout, address it with
`jj -R <repo>` or `git -C <repo>`; worktree-isolated sessions refuse
`cd <repo> && …`. On a shared checkout that reports a stale working copy, add
`--ignore-working-copy` and leave `update-stale` to its owner. Before handing
the user a command, check its preconditions read-only from the same session.

Follow repository publication policy. Create PRs only when explicitly requested
or required by that policy; committing or publishing a branch does not imply a PR.

## Route

| Task                                                     | Read                                              |
| -------------------------------------------------------- | ------------------------------------------------- |
| Commit, split, squash, reword, or reorder history        | [commits](references/commits.md)                  |
| Create or edit a pull request title or body              | [pull requests](references/pull-requests.md)      |
| Any mutation in a jj repo                                | [jj](references/jj.md)                            |
| Undo an accidental or partial change, keeping valid work | [rollback](references/rollback.md)                |
| Restack, retarget, or merge dependent PRs                | [stacks](references/stacks.md)                    |
| Create, resume, review, or close a jj task workspace     | [workspaces](references/workspaces.md)            |
| Investigate, annotate, split, or clean up jj history     | [history](references/history.md)                  |
| Merge two jj repositories or recover diverged histories  | [merging repositories](references/merge-repos.md) |
| Land, publish, verify landing, or clean up a task        | the `done` skill                                  |

## House style

- Treat repository history and templates as evidence, not authority. Match them
  only when their style is clear, useful, and not generated slop.
- Name the concrete outcome in the imperative. Add `type(scope)` only when
  required or genuinely clearer.
- Keep one intent per commit and per PR.
- Several PRs to merge or ship: handle each one individually, in order, and
  squash after its CI passes. No integration PR unless asked.
- Never invent rationale, links, validation, or attribution. Preserve real
  co-authors.
