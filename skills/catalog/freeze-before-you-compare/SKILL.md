---
name: freeze-before-you-compare
description: Use before comparing arms, models, rounds or code versions, and before crediting a score change to your own edit, to freeze inputs, change one thing, and stamp every number so it can be reproduced.
---

# Freeze before you compare

Source: Hamming, _The Art of Doing Science and Engineering_, ch. 5 (the shared design database), ch. 17 (degrees of freedom), ch. 27 (variance from tuned runs), ch. 2 (errors compounding through stages). His rule from running optimization studies on a shared design: "You simply cannot use a constantly changing database for an optimization study." An improvement may be due to a change someone else inserted, not the change you made.

This bites hard when several agents and people push to the same repos in the same week. In the Novartis Frontier run the grader design lived in a stack of open PRs, the screen was still open, and the hit tail differed by dataset. Any of those moving under a comparison makes the comparison meaningless.

## When to run it

- Before comparing arms, baselines, models, rounds or code versions.
- When a score moved and you are about to say why.
- Before a number is handed to someone who will rerun it.
- Before a long or multi-round run.

## Procedure

### 1. List everything that could move

Data table, split, seed, hit definition and tail, duplicate-collapse rule, feature set, model checkpoint, grader code, environment. Include things other people own.

### 2. Snapshot and hash them

Record file hashes, commit SHAs (for stacked PRs, the head of each PR you depend on), seed and config in one run record written beside the output.

### 3. Fix analysis choices before looking

Thresholds, cutoffs, filters and the top-k fraction are set once per study, before results are seen. Choosing them per arm or per subset spends a degree of freedom. Hamming called that "not honest data processing". If one was chosen after seeing results, say so in the report.

### 4. Change one thing per comparison

Two arms differ in exactly one recorded item. If they differ in more, it is two experiments.

### 5. When a score moves, diff the run records first

Before crediting your change, compare the snapshot ids of the two runs. Rule out a teammate's merge, a rebased PR, a regenerated split, a changed default.

> Novartis example. The noise ceiling moved from 50.0% to 57.1% with no change to data or model. The only thing that changed was which tail was scored. A run record that names the tail makes that visible in one diff.

### 6. Take the spread from runs you did not tune

Variance estimated from runs that were adjusted until they agreed is too small. Report spread from seeds or splits that played no part in choosing the configuration, or state that the spread is a lower bound.

### 7. Stamp every reported number

Each number in a README, slide or message carries snapshot id, commit and seed. Hamming's two reports from the same program disagreed because the data underneath had changed between runs. Pick a cut-off, state it, and decide on that. Do not chase up-to-the-minute data.

### 8. Merge upstream at the end, then rerun the headline

Hold upstream changes out during the study. At the end, merge, rerun the headline numbers on the merged state, and report both if they differ.

### 9. When you change something shared, push the notice

A changed constant, definition or dataset gets a version bump that consumers check at load time, plus a note where they will see it. Do not rely on people reading docs. "Blaming the users will not undo the errors."

### 10. Instrument long runs and pre-declare abort conditions

Emit reduced intermediate results (per-round hits, counts, the tail in use) as the run goes. Write down beforehand what would make you stop. A mis-set run should die in round 1, not be discovered after round 4.

### 11. Do not let errors compound across stages

In a multi-stage pipeline or a chain of agent handoffs, check each stage's output against a fixed standard before passing it on, so one stage's error is not amplified by the next.

## Output

Write this run record beside every result:

```
Study: ...                     Cut-off date/time: ...
Data: <file> sha256 ...        Split: ... seed ...
Hit definition: ... tail ...   Collapse rule: ...
Code: <repo>@<sha> (PR heads: ...)
Fixed before looking: thresholds / top-k / filters (yes/no, exceptions: ...)
Single difference between arms: ...
Spread from untuned runs: ...  (or: lower bound)
Abort conditions: ...
Rerun after upstream merge: ...
```
