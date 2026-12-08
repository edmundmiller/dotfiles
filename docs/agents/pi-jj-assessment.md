---
purpose: Record the Pi jj lock incident, integration assessment, and recovery boundaries.
applies_to: Pi jj integration selection and stale packed-refs lock diagnosis.
entrypoint: Keep task isolation explicit; inspect lock ownership before recovery.
verification: Installed helper versus direct jj output, source inspection, and package metadata.
update_when: Pi jj integration behavior, evidence, or recovery procedures change.
---

# Pi jj integration assessment

Assessed 2026-12-08 on Seqeratop with jj 0.46.0 and Git 2.54.0.
The user approved removing the automatic guard while retaining explicit jj tools.
[ADR 0006](../adr/0006-pi-jj-agent-experience.md) records the amended decision.

## Decision and existing custom integration

Remove `npm:pi-jj-auto` from `config/pi/settings.jsonc`.
Do not replace it with another automatic edit guard or command translator.
Keep jj, the version-control and workspace skills, and `pi-jj-git-align`.
Publishing still requires authority and the repository's normal closeout checks.

The repository previously had its own command-policy bridge. ADR 0006 records
its removal in favor of `pi-permission-system`. Current Pi sources do not contain
a replacement local jj edit guard. Custom workspace integration does remain in
`config/rex/jj-workspace.py`, exposed through `rex-jj`, and the guarded agent
launcher. Preserve those workspace owners rather than adding a second one.

## Incident evidence and uncertainty

Pi displayed a `pi-jj-auto/extensions/jj.ts` stack trace after failing to acquire
`.git/packed-refs.lock`. Running ordinary `jj log` outside Pi reproduced the exact
failure. This was a repository lock failure, not a Pi-only exception.

The lock's modification time was 2026-12-07 16:16:34 Central. Its 1,291 bytes
contained packed-ref data, not a PID or an owner record. At recovery, `lsof`
reported no open holder. The lock's inode and modification time were checked
again before moving it to a backup outside the repository.

A reflog entry records a push at 16:16:45, eleven seconds later. That timing does
not identify which program created the lock or prove that the push caused it.
An interrupted ref transaction is plausible. The responsible process and reason
for interruption remain unknown. Concurrent agents increase contention but are
not proof of this lock's origin.

After quarantine, ordinary `jj log` succeeded. The installed package's
`isJjRepo` and `getRevisionInfo` helpers completed three consecutive times.
That proves the lock obstruction was cleared, not that the helper's parsed
state was correct. Normal jj import also reported five unreachable commits
abandoned while importing the underlying Git changes; recovery did not run
`jj undo`, `jj op restore`, or an explicit history rewrite.

The preserved lock is local diagnostic evidence under
`~/Library/Caches/pi-jj-lock-recovery-*/packed-refs.lock`, not a backup of the
whole repository. Do not put it back over current refs after further writes.

## Why retire pi-jj-auto

The installed package and latest npm release were both 0.1.6.
Inspection of its shipped `extensions/index.ts` and `extensions/jj.ts` found:

- Revision checks run ordinary `jj log` without `--ignore-working-copy`.
  Such checks can snapshot the checkout and import/export Git state even when
  their caller only wants status. End-of-agent checks run for read-only work too.
- The helper splits change ID, description, and diff flag on newlines.
  A description's trailing newline moves the diff flag to the wrong position.
  In this checkout it returned `hasDiff: false`, while direct jj returned `yes`.
  The raw output ended with `classification\n\nyes`.
- The guard suggests `jj describe` for the same task, but has no successful
  command-result handler to acknowledge that resolution. A genuinely dirty,
  described revision still meets its blocking condition afterward.
- The guard cannot establish workspace ownership or isolate agents. It guards
  named edit/write tools and selected shell patterns, not every possible writer.
- The shipped `autoDescribe` path warns rather than describing automatically,
  despite broader claims in its README.

The parsing mismatch was reproduced against the installed helper. The resolution
loop and coverage limitations were established by source inspection, not a new
end-to-end runtime test. Neither defect proves that the extension created the
stale lock.

[Upstream commit eb2d0d5c5c](https://github.com/Artawower/pi-auto-jj/commit/eb2d0d5c5c)
from September fixes parsing and successful-resolution tracking. Upstream Git
reports package version 0.1.7, while npm still serves 0.1.6. A normal npm update
would therefore not acquire those fixes. The inspected Git version still omits
`--ignore-working-copy` and adds automatic description writes. Switching to it
would change behavior beyond repairing the published release.

## Alternatives checked

These descriptions came from current upstream documentation and source where
noted. Alternatives were not installed or runtime-tested during this assessment.

| Integration                                                               | What it adds                                           | Fit here                                                                 |
| ------------------------------------------------------------------------- | ------------------------------------------------------ | ------------------------------------------------------------------------ |
| Skills and explicit jj commands                                           | Existing workflow and workspace ownership              | Preferred baseline; no automatic edit guard                              |
| [pi-jj-git-align](https://github.com/ProbabilityEngineer/pi-jj-git-align) | Status and explicit publish alignment                  | Retain; already installed at latest npm 0.1.8                            |
| [manojlds/pi-jj](https://github.com/manojlds/pi-jj)                       | Turn checkpoints, restore, stacked PR publishing       | More automatic state changes and workflow overlap than needed            |
| [atomdmac/pi-jj](https://github.com/atomdmac/pi-jj)                       | Workspace lifecycle and agent delegation               | Useful isolation, but duplicates existing launcher and session ownership |
| [cole/pi-jj](https://github.com/cole/pi-jj)                               | Git command interception and rewriting                 | Reject silent translation, especially remote-operation mappings          |
| [pi-jj-suite](https://github.com/manusajith/pi-jj-suite)                  | Shared registry, workspaces, agents, review, dashboard | Too much overlapping lifecycle management for this problem               |

The installed `pi-jj-git-align` uses `jj --ignore-working-copy` for passive reads.
It polls every five seconds and uses synchronous subprocesses with five-second
per-command timeouts. Keeping it is not a claim that polling is free or that its
publisher replaces repository policy. Revisit it if status latency or duplicate
publish paths become a recurring cost. Do not use its initializer merely to
refresh status; initialization can change repository instructions.

## Prevention and recovery boundaries

- Give each writing task its own workspace. Conversation forks in the same
  checkout do not isolate edits. Workspaces isolate working copies, not shared
  Git refs or the jj operation log.
- Coordinate competing ref mutations when contention occurs. Separate workspaces
  alone do not eliminate repository-wide lock contention.
- Use `jj --ignore-working-copy` for passive UI reads. Explicit task commands may
  intentionally snapshot the current task's checkout.
- Avoid force-killing ref writers where possible. No evidence here establishes
  whether a signal, crash, or another failure left this particular lock.
- Never delete lockfiles automatically just because they are old. Resolve the
  actual Git common directory, inspect open holders, coordinate writers, and
  recheck the file before moving an established stale lock to a preserved backup.
- If the lock has an owner or changes during inspection, stop recovery and let
  its owner finish. A missing `lsof` holder alone is not sufficient proof.
- After recovery, rerun the originally failing command and relevant integration
  checks. Do not treat a cleared lock as proof of correct state parsing.

## Rechecking the package evidence

```bash
npm view pi-jj-auto version time.modified repository --json
npm view pi-jj-git-align version time.modified repository --json
jj --ignore-working-copy log --no-graph -r @ -T 'description'
jj --ignore-working-copy log --no-graph -r @ -T 'if(diff.files(), "yes", "no")'
```

Compare direct jj output with the installed package helper in a disposable
checkout if investigating a future release. Do not re-enable the retired guard
in a shared checkout solely to reproduce its old behavior.
