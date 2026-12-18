---
name: pr
description: Writes, refreshes, or explains a pull request and checks readiness for human review. Use for /pr, preparing or opening a PR, rewriting a title or description, making a change easy to review, or a read-only readiness check on a PR or stack. Excludes standalone code review, responding to review comments, and landing.
---

# PR

Write for someone who never saw the conversation. A reviewer today, the author six months from now, and an agent investigating a regression should all be able to tell **why this changed, how it works, and what must stay true**.

## Recover the intent

Read the request or issue, relevant discussion and work trace, existing PR body, and full task diff. Identify the repository, base, and head. Isolate this PR from its stack parents and label any unpublished work. For a refresh, inspect the new delta and revisit affected claims.

Find the moment that explains the diff. What observation changed the diagnosis? Which constraint ruled out the obvious fix? What did the user decide, and what did the implementer choose? Keep only the facts that change how someone would judge or modify the result. Omit the session chronology, private details, and dead ends unless they explain a tradeoff. Flag unknown intent or assumptions rather than inventing a rationale.

## Show the change

Write an outcome-focused title. Open with a concrete case: who encountered what problem, and what happens now? Preserve useful human context and required template fields. Use `version-control` for house style.

Put the most revealing comparison near the top. Use `show-me` when available. Match the view to the question: paired captures for appearance, a short event sequence for timing, a state table for ownership, or an annotated hunk for a local rule. For a small change, one example can do the whole job.

Caption the view with the conclusion a reader should draw. Explain the tradeoff beside the relevant code and link to that revision. Name the constraint a future edit must preserve and, when known, what would make the decision worth revisiting. Keep the full diff accessible.

## Ground the explanation

Include evidence only when it helps a reviewer assess a non-obvious risk or reproduce a consequential claim. Ask what observation would disprove the claim. Reuse evidence from the described revision or run the narrowest permitted check. Give the relevant input, observed result, and a durable link or reproduction step.

Separate illustrations from executed checks, and self-review from independent approval. Keep risks, gaps, recovery limits, and any real reviewer question visible.

Read [preparation notes](references/preparation.md) for comparisons, walkthroughs, rollout risk, or authorized publishing. Use [design and sources](references/design.md) only when revising the skill.

## Read it six months later

Imagine the chat is gone and the preview has expired. Can someone reconstruct the decision from the PR alone, find the responsible code or test, and tell what remains uncertain? Put missing context in the body. Recheck the base and head; refresh affected evidence or mark it stale.

Return a draft by default. Publish only when the user explicitly requests that write or repository policy requires it. Follow `version-control` for authorized writes.

Keep requested readiness checks read-only. Use only `pr-review-handoff`'s current-head checks, mergeability, review-thread inspection, and stack audit. Report blockers without repairing them. Readiness for human review does not imply merge readiness. Leave reviewer coordination and landing to separately requested workflows.
