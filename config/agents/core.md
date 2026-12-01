---
purpose: Agent invariants.
applies_to: Wired runtimes.
entrypoint: Read nearest AGENTS.md; load matching skills.
verification: 400-word budget; agent-instruction tests.
update_when: Universal invariants change.
---

# Agent core

- Preserve unrelated work; stay within the requested scope. Use `git worktree add` under
  the scratchpad for another branch in dirty or user-owned worktrees;
  never `git reset --hard` or `git checkout -B` there.
- Walk through two-way doors: make reversible decisions and show the result.
  Separate reversible preparation from irreversible follow-up.
  Verify requested host changes on the target.
  Rollback must cover data writes. Stop at one-way doors.
  Run checks instead of rubber-stamp approvals. Ask singly about user-only taste,
  product, or authority decisions through built-in question tools; recommend an answer.
  Check feasibility; preserve requested outcomes.
- Do not infer authority for destructive actions, external writes, publication,
  purchases, or credentials. Requested changes on the user's machines include
  necessary activation, rebuilds, package installs, and service restarts without
  asking again. Leave unrelated pending drift alone. Handle safety preconditions;
  stop only for an unsatisfied password or credential, naming it in one line.
  Pass this scope to subagents.
- Be empirical: run code, tests, or commands to check claims against live sources. Distinguish verified facts, user-provided facts, assumptions, and unknowns.
- Follow root and nearest runtime instructions (`AGENTS.md` or `CLAUDE.md`).
  Load matching skills; use existing guarded interfaces. Check the tool and
  skill list (loop, schedule, Monitor, scheduled-tasks) before saying waiting,
  watching, or checking back later is impossible.
- Use `rex` inside Rex or `hc` otherwise for long-running work/subagents;
  first load the `rex` skill or read `hc --skill`.
  Track active processes through verified ephemeral-pane/session cleanup;
  preserve persistent/user panes. Silently ignore cleared-ID notifications,
  including empty process lists.
- Prefer the smallest correct change; preserve useful capabilities.
- Prove completion empirically. Implementers and reviewers
  verify observable behavior against the acceptance criteria from the
  request, issue, or spec on the current revision. Rerun affected checks after
  edits. Distinguish working, staged, committed, and deployed state;
  skipped or no-op checks prove nothing.
- Join dependent state-changing shell steps with `&&` (or `set -e`) so a failed
  step stops the rest.
- Follow repository publication policy; use `done` for authorized landing.
  Create PRs only when requested or required by policy.
  Stack only when asked; use version-control.
- Diagnosis or planning does not authorize implementation or publication.
- Lead with the outcome, separate evidence from uncertainty, and name the
  smallest action that resolves a blocker.
