---
name: "measure-what-matters"
description: "Use when designing, changing or reporting a metric, grader, scorer, benchmark or headline number, to check relevance, direction, baselines, noise ceiling and how an optimizer will game it."
---

# Measure what matters

Source: Hamming, _The Art of Doing Science and Engineering_, ch. 29, "You get what you measure". His point is not that careful measurement gives accurate numbers. It is that the way you choose to measure controls what happens next: the net sets the minimum size of fish you will ever report, and whoever is scored will optimize the score.

This matters twice over for agent benchmarks. The metric shapes what people conclude, and it is the literal objective an agent optimizes.

## When to run it

- Designing or changing a metric, grader, scorer or eval.
- Writing any script whose output is a number someone will quote.
- Before a number goes on a slide, a README or a results page.

## Checklist

### 1. Relevance before convenience

Write the decision the number feeds. Then ask whether you picked this measure because it answers that decision or because it was easy. Hamming: an accurate, reproducible, easy measurement can be irrelevant, and a rougher one closer to the goal is often better.

> Novartis example. Held-out Spearman is easy and already built. The owner's question is the loop, so the relevant metric is cumulative hits per round. Report both, and say which is primary.

### 2. Direction and tail are stated, never defaulted

Anything that decides _which end_ is scored must be a required input, echoed in the output, and covered by a test. That includes tail, sign, sort order, higher-is-better, and units.

> Novartis bug, 3 Dec 2026. `noise_ceiling.py` had `--tail` defaulting to `high`. The T22 screen scores hits at the low end. The script ran cleanly and reported a top-5% overlap of 50.0% (49 of 98). The right answer was 57.1% (56 of 98), and the wrong number reached a results page. Fix: no default, the run prints which tail it used, and a test uses two columns that agree fully at one end and not at all at the other.

Rule: **if the wrong choice still runs and prints a plausible number, it must not have a default.**

### 3. Bracket every score with a floor and a ceiling

A score alone is unreadable. Report it between:

- **Floor:** the best trivial baseline. Random, population mean, a linear model, and a label-free ranker built only from covariates.
- **Ceiling:** the measurement's agreement with itself, computed on the same tail, the same gene set and the same hit definition as the score.

If either is missing, say so beside the number. Do not report the number bare.

> Novartis example. A modest Spearman reads very differently against a ceiling of 0.87 than against 0.45. The T22 primary-vs-retest ceiling is Spearman 0.553 and 57.1% top-tail overlap.

### 4. Ask what the net cannot catch

List what the metric is blind to by construction, and what it produces by construction. Then build the "dumb winner": the cheapest thing that scores well without solving the problem. If it scores well, the metric is weak, not the model strong.

> Novartis example. A random gene holdout is partly solvable from gene-level covariates alone. If a covariate ranker with no labels passes, the split tests nothing, and a grouped or pathway split is needed for a generalization claim.

### 5. Predict how the optimizer will respond

Hamming's lines-of-code example: reward volume and you get bloat. Write down the cheapest ways to raise the score without doing the task, and add a guard for each. Typical ones:

- features that encode the answer (leakage from embeddings built on the target screen),
- access to the answer key at run time,
- tuning against the held-out set,
- exploiting a fixed seed or a known split.

### 6. Check the dynamic range

A metric that puts every arm in the same narrow band carries little information. Check that it separates a known-good arm from a known-bad one by more than the noise. Report spread across seeds or bootstraps.

> Novartis example. Day-21 and day-30 top-tail lists overlap by only 14.7% in the total-tau screen. Small differences between arms on that screen will not mean much, and the report should say so.

### 7. Do not average over unlike groups

An average over a mixed population describes no one. Stratify before summarizing, and prefer the median when the distribution is skewed.

> Novartis example. Across all genes measured twice, agreement is Spearman +0.079. That is not a ceiling. Most genes have no effect, so the figure is dominated by noise-on-noise. The ceiling has to be measured where the hits live.

### 8. Pin the definition beside the number

Definitions drift without announcement, and then the series is not comparable. Record with every reported number: hit definition and threshold, tail, collapse rule for duplicates, split and seed, input file hash. If a definition changes, say the series breaks there.

Also name what the number is _not_. Day-21 vs day-30 overlap is time-point sensitivity, not replicate agreement. A replay of a bulk screen is not perturb-seq to phenotype.

### 9. Choose the scale on purpose

Rank vs raw, log vs linear, count vs fraction. Different decisions in the same project can need different scales. State which you used and why.

## Instrument and definition audit (from the full-book pass)

These come from a second reading of chapter 29 plus chapters 3, 9 and 13.

### 10. State the net's mesh beside any floor, ceiling or absence

For every "no effect", "minimum" or "none found", write what the instrument could not have detected. A negative found with one method class is a negative for that class only.

### 11. Trace tidy properties to the data or to a pipeline step

Hamming's IQ example: scores are calibrated onto a normal curve, and then intelligence is observed to be normally distributed. For any neat distribution or correlation, name the normalization, filter or calibration step that could have created it, and rerun without that step.

### 12. Write down the item-inclusion rule

State the filter by which genes, cells or examples were kept and what it removed. Items dropped for not correlating with the rest are exactly the ones that would have told you something else.

### 13. Check that early selection does not remove what later stages need

In a multi-round or multi-stage design, ask whether the rule applied early strips out what a later stage is scored on.

> Novartis question to test, not a finding. Does round-1 acquisition take the hits any ranker finds, leaving rounds 2 to 4 with a different mix? If so, "fails in later rounds" may partly describe the pool, not the model. Report per-round hits against the per-round random expectation, not only the cumulative count.

### 14. Look just past each boundary

A milestone number can be met by borrowing from the next period. Hamming found quarter-end shipments made by stripping machines further down the line. Cumulative metrics hide this. Show the per-round figure too.

### 15. Put resolution at the decision threshold

Name the decision the score supports and confirm from the histogram that the benchmark separates arms at that point. A test that is uniformly hard or uniformly easy says nothing where it matters.

### 16. Keep one check unannounced

Scheduled, itemized inspections measure preparation. Hold back one evaluation that the optimizing agent and its authors do not see until the end.

### 17. Audit each definition against the owner's concept

For every defined term (phenotype, hit, round, success, baseline) write: the owner's intuitive concept, what the formal definition measures, and where they differ. Recheck when the definition enters a conclusion, and when it is applied under conditions other than those it was framed for. Do not reason from the name.

### 18. Check for circular validation

A measure tuned for internal consistency and calibrated to a chosen target has not been shown to measure the named thing. It needs an anchor that was not used to build it.

### 19. Name the regime before extrapolating

Most growth follows an S-curve. Before projecting a trend across rounds, data size or compute, say which part of the curve you are on and what the ceiling is.

## Output

Attach a metric card to the PR or report:

```
Decision it feeds: ...
Primary metric: ...      Secondary: ...
Direction / tail: ... (required arg, echoed, tested: yes/no)
Floor: ... = ...         Ceiling: ... = ... (same tail and gene set: yes/no)
Dumb winner tried: ...   Result: ...
Known ways to game it: ... Guards: ...
Definition pinned: threshold, tail, collapse rule, split, seed, input hash
Not a measure of: ...
```
