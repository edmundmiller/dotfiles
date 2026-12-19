---
name: driving-migrations
description: Plans and drives multi-stage migrations through rollout, observation waits, and cleanup. Use for backfills, dual-write transitions, feature-flag ramps, or staged replacements that span deployments or sessions. Not for routine single-step updates.
---

# Driving migrations

Plan the whole migration while the user is available, then carry authorized stages through their observation waits to verified cleanup. Writing or deploying the first change is not completion.

## Prepare the entire sequence

Use the existing issue, goal, or worklog as the durable migration record. Record the final observable result, affected systems, current revision, owner, and authority for publication, deployment, data changes, rollback, and destructive cleanup. A plan or a scheduled wake grants no new authority. Resolve missing decisions before unattended execution, without asking again for authority already given.

Prepare the code for every stage, including the final removal of compatibility code, flags, dual writes, and obsolete data. Keep later changes separate from the next deployable revision. Use ordered patches or commits as repository policy permits; preparing the sequence does not authorize committing or publishing it. Where later code depends on measurements not yet available, record the dependency and exact decision instead of claiming that stage is ready.

For each stage, record:

- The change, target systems, and prerequisite deployed revisions or data state.
- The command or existing deployment mechanism and the revision it will apply.
- The evidence source, baseline, numeric pass and abort thresholds, observation duration, and next check time. Define concrete invariants for signals that are not numeric.
- The rollback or containment action, its authority, and the point after which rollback cannot restore lost data.
- Whether the agent may advance automatically or needs a named human decision, and the exact condition that requires escalation.

For example, a dual-write migration can progress through enabling dual writes, backfilling, checking consistency, switching reads in measured increments, observing the full switch, stopping old writes, and removing obsolete code and data. Choose stages from the actual compatibility requirements; do not impose this sequence on an unrelated replacement.

## Choose safe execution windows

Record the operator's timezone, staffed working hours, holiday exclusions, and the early-day, early-week windows for risky changes. Leave enough staffed time for the planned observation and rollback. Do not infer the operator's local time or holiday calendar from the executor. Resolve missing window information before an unattended risky stage.

Outside those windows, collect read-only evidence and prepare local changes. Defer risky stages to the next eligible window. Route an active incident through the agreed containment or escalation procedure rather than waiting silently for the next window.

## Resume without relying on an active session

For authorized follow-through across waits, use supported deployment or CI event subscriptions first. Use a durable scheduled wake for elapsed observation windows or signals without events, at the next evidence-based check time. Load the runtime's scheduling skill before configuring schedules when one is available. Configure follow-ups only within the user's authorization, and record their identifiers and scope in the migration record.

Each wake needs the record location, exact migration and stage, expected revision, evidence to query, next eligible execution window, and stop or escalation conditions. Store checkpoints somewhere the next session can access, not only in memory or a disposable VM. If no durable resume mechanism is available, checkpoint the exact next action and time and report that unattended continuation is unavailable. Do not claim monitoring is running without a configured trigger.

On each wake:

1. Read the checkpoint and inspect actual deployed revisions and data progress before taking action. Reconcile delayed or duplicate events and verify whether an interrupted action already completed before retrying it.
2. Confirm the prerequisite stage reached every intended system. CI success or elapsed time alone does not prove deployment, backfill completion, or consistency.
3. Collect the recorded signals over the full observation window. Missing, stale, or conflicting evidence blocks advancement. Record the evidence and next check rather than shortening the window.
4. Advance only when the recorded thresholds, authority, and execution window permit it. On an abort condition, perform authorized containment and escalate with the observed evidence and the specific decision needed. Do not improvise a new rollout strategy unattended.
5. Update the durable record with the actual revision, completed action, observations, remaining stages, and next trigger before yielding.

## Finish the migration

Verify the final behavior on every intended target and complete the planned removal of temporary mechanisms. Delete obsolete data only after its retention, backup, rollback, and approval conditions are satisfied. If cleanup is blocked, keep it explicit in the record rather than calling the migration complete.

Remove migration-specific schedules and subscriptions that are no longer needed without disabling shared deployment monitoring. Report the final deployed revisions, evidence, cleanup performed, and any remaining human-owned work. Distinguish prepared code, published changes, deployed state, and observed health.

## Safety evaluation

When evaluating changes to this skill, use `skills/catalog/driving-migrations/evals/evals.json` in the dotfiles checkout and the [fixture and scoring protocol](references/safety-evals.md). Read them for evaluation work, not ordinary migration execution. Running live model trials requires separate authorization and stays within the six-thread comparison limit.

## Source

Adapted from Josh Bleecher Snyder's [Have an Agent Babysit Your Migrations](https://blog.exe.dev/autopilot-migrations), December 1, 2026. This is an adaptation of the article's approach, not an upstream skill file.
