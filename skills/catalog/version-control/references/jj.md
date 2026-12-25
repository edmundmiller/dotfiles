# jj

Applies when `jj root --ignore-working-copy` succeeds.

- Use jj commands; jj snapshots automatically. Do not stage or commit with Git.
- A Codex Desktop Git worktree stays on Git. Never initialize jj inside it.
- Use read-only jj commands for inspection. Run Hunk only from a Git root.
- Shape the current change in place with `jj describe` and `jj squash` only in
  a workspace this task owns. In a checkout other sessions also edit, jj
  snapshots their edits into your change: use the recipe below or a task
  workspace before the first edit. Run `jj new` only when starting another
  intent. Never `jj edit` just to inspect.
- Use `done` for authorized publication and cleanup; it proves remote equality.

## Commit some paths from a dirty working copy

```bash
jj new main@origin --no-edit -m "<message>"   # prints the new change ID
jj restore --from @ --into <rev> <paths>
jj diff --stat -r <rev>                       # must list every intended file
```

`snapshot.auto-track` can leave new files untracked without a warning, so the
restore skips them. If the stat misses a file, run `jj file track <path>` and
restore again. Unlisted paths stay in the working copy.

## Move another workspace's `@`

State read minutes ago may be stale: other sessions commit, rebase, and push.

1. Immediately before moving it, re-read `jj op log --limit 5` and
   `jj log -r '<workspace>@ | <workspace>@-'`.
2. Rebase the task commits onto that current parent first, then rebase
   `<workspace>@` onto the task tip. Stop if either changed since step 1.
3. Confirm that `jj diff --stat --from <old-parent> --to <task-tip>` lists only
   the task's files, and that uncommitted edits are unchanged.

## Colocated workspaces

With jj 0.46 or newer, `jj workspace add` from a colocated workspace also
creates a Git worktree (`git.colocate` defaults to true). Before using Hunk or
other Git tools in a child, both of these must resolve to the child checkout:

```bash
jj root --ignore-working-copy
git rev-parse --show-toplevel
```

Existing non-colocated children stay that way. To convert one, confirm its jj
root, run `pwd` and `jj log -r @`, then `jj git colocation enable` inside it.
Otherwise review with `jj diff --git -r @`. Never run `jj git init --colocate`
inside a Git-only worktree.
