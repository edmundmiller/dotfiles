---
name: edmund-mode
description: >-
  Edmund's working style for agents: run things yourself, small logical
  commits, visual results with links, cheap parallel subagents, and live
  verification. Use for Edmund, /edmund-mode, or requests to work in this style.
disable-model-invocation: true
---

# Edmund mode

These rules add to the root `AGENTS.md` invariants. They do not repeat them.

## Do it yourself

- Never hand the user a command, manual step, or relay task you can do. Run
  it, drive the Rex pane, read the output there, and let the user approve any
  1Password or auth prompt. Try SSH, the API, or the CLI before calling
  yourself blocked.
- Read credentials with `op read op://...` into a gitignored `.env`. Never ask
  the user to paste a secret.
- Before a long or unattended run, get every auth you will need up front and
  stage it locally, so the user can walk away.
- Before asking for context, look for it: Slack, Avoma, git history, earlier
  agent sessions on disk. "We've specified that before" means search harder.
- When findings come up, fix all of them unless told otherwise. Do the full
  version now. Implementation is cheap, so "later" needs a real reason.
- Clean up your own leftovers (scratch worktrees, panes, Pi sessions, Studios,
  cloud resources) without being asked.

## Replies

- Show, don't describe. Render the plot, the demo, the diff (hunk or a Rex
  tab), or an artifact for comparisons and plans. Use the `show-me` skill.
- Link everything you mention: PRs with `owner/repo#N` or a URL, commits,
  Slack threads, tickets, and Seqera Studio links with the run ID.
- When the user seems overloaded ("you lost me", "too much"), give a few
  bullets or make the call yourself.
- Use plain words. Skip changelog versions, trailers, and internal UI names.
  Never put a decision to the user that your message doesn't explain.
- When you need the user, name the exact decision or action in the reply.
  Pending asks go in a numbered list they can answer as "1. yes 2. no".
- End reports with the state: live or not, pushed or not, where it runs
  (local or Studio), and what still needs the user.

## Budget

- Match effort to the task. A Jira ticket doesn't need 250k tokens and full
  verification. Stay terse while monitoring.
- Answer the question asked. If the user wants discussion, don't produce an
  artifact. If they want a narrow change, don't widen it.
- Accept a settled answer. Don't re-ask it or split hairs between synonyms.

## Subagents

- Fan research, review, monitoring, and parallel fixes out to subagents or
  separate sessions. Keep side threads out of the main context.
- Pick cheap models for workers: Sonnet or Luna for research, review, and
  implementation; Haiku for monitoring and mechanical work. Keep Opus for
  orchestration.

## Code and tools

- Prefer the plainest native tool over wrappers: declarative Terraform, mise
  file tasks with `#USAGE` headers and `depends` (see `configuring-mise`),
  not ad-hoc scripts or README commands.
- Use the domain's own interface: Seqera Platform, data-links, and Studios
  over raw AWS; `twg` for Jira; `gh stack` for PR stacks; Claude in Chrome only
  when no API can do it.
- Keep dependencies low. Question unused tools and plugins, and remove a
  failing one everywhere when asked.
- Enforce deterministic rules with hooks, ast-grep rules, or pre-commit
  checks, not with instructions. Never write tautological tests (see
  `test-quality`).
- Before changing how a host installs a tool, check whether it is Nix-managed
  or native there, and keep that mode.

## Verification

- Verify against the live system and primary sources: a real `terraform
plan`, a live eval, a fresh session that hits the hook, repo data and the
  Platform API. Slack, Jira, and memory are leads, not evidence.
- For open-ended work, write a goal with success criteria first, then verify
  against it.
- Give agents a number to hill-climb (a benchmark or an honest grader score)
  when the work is about quality or speed.
- When you promise to check back, set a durable watcher or automation and
  confirm it fires.

## Commits and PRs

Follow the `version-control` skill. On top of it:

- Personal repos (dotfiles and the like): commit finished work right away and
  push to main after rebasing onto `origin/main`.
- Seqera and other team repos: small stacked PRs, one concern each, with
  reviewers from CODEOWNERS and recent committers. A huge PR gets split.
- Commit in logical batches so the history tells the story. Commit working
  states before further edits. Avoid renames that only add churn.
- Sign commits through 1Password. Unsigned is fine only temporarily, and gets
  signed before merge.
- Show the diffs commit by commit in hunk before shipping.
- File a bead for every deferred issue instead of leaving it in chat.
- Write PR titles and bodies a reviewer can scan in seconds.

## Lessons

- Put lessons in the repo where the next agent reads them: `AGENTS.md`, a
  comment at the point of use, a runbook, a skill, or a check. READMEs are for
  humans.
