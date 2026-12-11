---
name: "why-believe-this-result"
description: "Use before trusting or reporting a result from a benchmark, simulation, replay, pipeline or analysis script, or before relying on a dataset, paper or expert claim, to check inputs, instrument and your own bias."
---

# Why should anyone believe this result?

Source: Hamming, _The Art of Doing Science and Engineering_, ch. 18 to 20 (simulation), 26 (experts), 27 (unreliable data). His standing question for any simulation was "Why should anyone believe the simulation is relevant?" Effort spent, compute used and clean output are not answers. A benchmark replay, a grader and an analysis script are all simulations in his sense.

Work through the three parts in order. Each step names what to do and what to write down.

## When to run it

- Before reporting any number from a benchmark, replay, simulation or script.
- When taking in a new dataset or a table from a paper or portal.
- When a plan rests on something a paper, a model's reputation, an expert or an earlier session said.

## Part A. The inputs

Hamming's experience was that data is generally much less accurate than advertised, and he learned never to process data before examining it.

1. **Pretest before processing.** Row counts, duplicate keys, missing values, ranges, outliers, sign conventions. Do this before any split or model.
   > Novartis example. The T22 table has 40,872 rows over 22,739 gene symbols, with 4,880 symbols appearing more than once. A collapse rule has to exist before the split is drawn.
2. **Check provenance against an independent copy.** Do not trust a repackaged table because it is popular.
   > Novartis example. All 18,469 GeneDisco `RSA_Down` values were matched to the paper's Supplementary Data 2 within 5e-10.
3. **Ask how it was gathered and what it actually measures.** Assay, cell type, time point, sort gates, who collapsed what. Total tau is not tau aggregation. A cancer line is not a neuron. Bulk is not single-cell.
4. **Discount stated accuracy.** Hamming's rule of thumb: the next independent measurement lands outside the previous 90% limits most of the time. Prefer agreement you measure yourself (a retest screen) over a published FDR or error bar.
5. **Do not let the careful part vouch for the guessed part.** Mark every input as measured, derived, or guessed. A precise pipeline on proxy features has the reliability of the proxy.
6. **Garbage in is not always garbage out.** Ask whether errors in this input get averaged out or corrected downstream, or sit exposed. Spend the checking effort on the exposed ones.

## Part B. The instrument

Hamming: without redundancy there can be no check on reliability.

7. **Known-answer test.** Run the code on a case where you know the right answer and where the wrong setting gives a different one.
   > Novartis bug, 3 Dec 2026. A noise-ceiling script defaulted to the high tail on a screen whose hits are the low tail. It ran cleanly and reported 50.0% instead of 57.1%. The test that now guards it uses two columns that agree completely at the bottom and not at all at the top.
8. **Null test.** Shuffle the labels or run a random policy. The result must fall to chance. Be prepared to conclude there is no signal. In Hamming's story of the switch box wired to a random source, not one scientist said "there is no pattern".
9. **Compute the headline a second way.** Use an independent path or an invariant: counts that must add up, a quantity that must not change under a transformation. In the tail bug the Spearman was identical under both tails while the overlap moved. One metric being invariant to a setting and another not is a clue to look at that setting.
10. **List every option where the wrong choice still runs.** Tail, sign, sort order, join key, top-k boundary, which column is the phenotype. Each one is required, echoed in the output, and tested.
11. **Confirm meaning with a positive control or the person who owns it.** Hamming and a colleague both read the same equation with no doubt and meant different things by it. Do not infer direction from a column name.
    > Novartis example. MAPT knockdown scores −15.07 on T22 and is called a negative hit. Knocking down MAPT is known to lower tau oligomer, so negative means less aggregation. That control, not the header, fixes the tail.
12. **Check stability.** Rerun with other seeds, splits and thresholds. If the conclusion flips, report it as unstable.
13. **Start simple and read the rows.** Run the smallest version first and look at actual outputs, not only the summary. Hamming distrusted volume of output as a substitute for a feel for the system.

## Part C. You, and the experts

14. **Write the expected result and what would change your mind before running.** Then fix splits and thresholds before seeing held-out data. Hamming compared many simulations to Rorschach tests: adjust until you see what you hoped for. Medicine needed double-blind trials because honest doctors could not avoid it either.
15. **Treat an expert claim as a claim with assumptions.** Write down what it rests on and whether those conditions hold here.
    - "It can be done" is probably right.
    - "It is impossible", "it is not novel", "model X is the standard" each deserve a second opinion or a direct test.
    - Ask Hamming's question: "What would you accept as evidence you are wrong?" Then build that evidence.
    > Novartis example. Geneformer is treated as a variable, not a given, and the grader reports whether winning arms used it. A skeptical audience that says "I can do that" is answered with baselines printed beside every score, not with features.
16. **Apply the same rule to yourself.** Earlier notes, memory entries and your own previous claims are expert opinions with a date. Check that what they name still exists and still holds.
17. **Separate the reliability of the simulation from the reliability of reality.** Hamming's spaceflight story: a 99.44% figure described the simulation, and the director believed it described the flight. Say plainly what the result is a result _about_.

## Part D. Claims, negatives and explanations (from the full-book pass)

These come from chapters 1, 6, 8, 9, 16, 22, 24, 26 and 27.

18. **Envelope check on every quantitative claim.** Hamming recommended quick modeling whenever you hear a quantitative remark. Do it first with definite numbers you have a feel for, then again with named parameters to see which one the conclusion turns on. Check that two claims you are relying on are compatible with each other. If a claim cannot be modeled at all, it is not yet a definite claim. Ask for one.
    > Novartis example. Hits are the top 5% and each round picks 250 genes, so random selection expects about 12.5 hits a round. Any per-round count should be read against that before anyone calls a round a success or a failure.
19. **Raise a doubtful number when you first see it.** Post the check in the thread at once. Misconceptions are cheapest to clear while they are forming.
20. **Record negative verdicts with their reason and conditions.** Hamming forgot why an idea of Tukey's had been bad (the equipment of the day), remembered only that it was bad, and missed the fast Fourier transform. For every "does not work", "not available" or "cannot be done", log the essential reason, the conditions it depended on, and a "revisit if" trigger. A verdict with no surviving reason is unverified.
    > Novartis example. "The aggregation screen is not obtainable" was a bare label. One lookup overturned it.
21. **Scope a negative to the method that produced it.** "No signal with a linear model on these features" is not "no signal". "Fails in rounds 2 to 4" is a statement about one model in one setup.
22. **Treat negatives and positives asymmetrically.** "It works" is probably right. "It cannot work" needs a second independent attempt (another seed, harness or implementation) before it is reported.
23. **Fit is not mechanism.** When an explanation fits, write at least one structurally different explanation that predicts the same observations, ask whether the current measurement can tell them apart, and name the measurement that would. Report "consistent with" until then.
24. **Did the method cause the gain?** Before crediting a new method, run a sham change (same effort, same extra tuning, no real difference) and an equal-effort baseline. Separate a capability demonstration from evidence of benefit, and test whether the gain transfers to a changed context.
25. **Record how a method got its result, not only the score.** Mechanism, brute force and leakage can produce the same number. When a method works in one setting and fails in a similar one, write that you do not yet know when it works.
26. **Do not accept "not enough data or compute" untested.** Find a test that separates capacity from formulation before scaling.
27. **Kill criterion, then the other side.** Before defending a conclusion, write the observation that would make you drop it and go look for it. When confidence is highest, spend one bounded pass writing the strongest opposing case.
28. **High-dimensional sanity.** For any similarity or distance in an embedding space, compute the shuffled null first, since near-orthogonality is the default. If an optimum lands on the edge of a sweep, the range was too narrow.
29. **Check wording when eliciting judgments.** When asking a person or a model for a judgment, ask in a neutral or opposite framing too. Leading questions return the answer they led to.
30. **Look for double counting before aggregating.** The same item under two names inflates totals. Gene symbols and aliases are the usual case.
31. **Run the pilot through the real path.** A small test that goes through different code, people or scale validates nothing about the main run.

## Output

Attach this to the PR or report. Leave a line blank rather than guess, and say what was not checked.

```
Result: ...
It is a result about: ...      It is not evidence for: ...
Inputs pretested: ...          Provenance checked against: ...
Known-answer test: ...         Null test: ...
Second computation / invariant: ...
Silent options (required + echoed + tested): ...
Positive control for direction: ...
Stable across seeds/splits: ...
Expected beforehand: ...       Would change my mind: ...
Not checked: ...
```
