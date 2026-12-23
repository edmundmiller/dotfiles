# Conditions, expression and time

## When this matters

Constraining a model with expression data, predicting a drug or nutrient effect, simulating a batch or fed-batch culture, or explaining why a model misses a carbon-source switch.

## Rules

| Situation                                 | Choice                                                                           | Reason                                                                                                            |
| ----------------------------------------- | -------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------- |
| Expression for an enzyme                  | Scale or cap the upper bound                                                     | Enzyme level limits maximum flux. High expression does not force flux if substrate is short.                      |
| Treating mRNA as that cap                 | State it as an assumption                                                        | Translation, activation and protein turnover can decouple protein from mRNA, and the book calls validity debated. |
| Continuous cap (Colijn)                   | Capacity of the target flux, drug versus control, as a log ratio                 | Needs no labeled training set.                                                                                    |
| On/off threshold (Becker and Palsson)     | Disable genes below a threshold                                                  | Report how calls change with the threshold.                                                                       |
| Agreement maximization (Shlomi)           | FBA first, then maximize reactions whose activity matches expression             | It is a nested optimization, so record both stages.                                                               |
| Regulation known, no expression data      | Boolean rules that open and close reactions each time step                       | Qualitative only, and it assumes regulation finishes within one step.                                             |
| Slow regulation (e.g. mRNA sequestration) | Do not trust Boolean FBA                                                         | The update has no memory beyond the current state.                                                                |
| Time course                               | Quasi steady state: solve FBA per step, then integrate biomass and substrate     | Valid only if metabolism adjusts faster than the environment.                                                     |
| Two carbon sources used in sequence       | Add regulation                                                                   | Without it the model consumes both at once and cannot show diauxie.                                               |
| Which nutrient was the culture on         | Rank nutrients by distance from their optimum to the expression-constrained cone | Report the rank. In the unpublished example, 6 candidates gave top 1 every time, 18 gave top 4.                   |

## Effect claims

An expression-derived effect needs all of these:

- Control versus control. Noise without drug must not produce the same effect.
- Resampled controls and treatments, with an interval (the slides show 95%).
- Gene labels randomized. The effect must be specific to the target, not general suppression of metabolism.
- A check against known pharmacology. Colijn's model called triclosan, a known inhibitor, an enhancer. Report such conflicts.

## Dynamic FBA step

1. Take the substrate concentration `Sc` from the last step, plus any feed.
2. Convert to the uptake available per biomass: `Sc / (B * dt)`.
3. Cap uptake at the smaller of that and the physiological maximum, then solve FBA for uptake `Su` and growth `g`.
4. Integrate with `Su` and `g` constant:
   - `B(t+dt) = B * exp(g*dt)`
   - `Sc(t+dt) = Sc - (Su * B / g) * (exp(g*dt) - 1)`

Both course notes, as extracted to text, give the substrate formula as `Sc = Sc0 (X/g)(e^gt - 1)`, without the subtraction or `Su`. That is dimensionally wrong. Do not copy it. Handle `g = 0` with `Sc - Su * B * dt`.

## Pitfalls

- **Negative concentrations.** Step 2 assumes constant biomass, step 4 lets it grow. Detect: `Sc < 0`. Fix by shrinking `dt` or ending the step at depletion.
- **Gene change read as flux change.** A downregulated enzyme off the bottleneck does nothing. Detect: check which bounds are active.
- **Distance to one optimal point.** A nutrient optimum may not be unique. Measure distance to the whole optimal set, not the vertex the solver returned.
- **Too few genes for a label shuffle.** The smallest possible p value is 1 over the number of distinct labelings.

## Verify on a toy case

Use the network in [stoichiometric model](stoichiometric-model.md) with `vin <= 10`, `v2 <= 6`, `v3 <= 8`. Capacity is max `vout`.

- Halve only `v3` (cap 4): capacity stays 10.
- Halve only `v2` (cap 3): capacity stays 10.
- Halve both: capacity is `3 + 4 = 7`.
- Shuffle the ratios `(0.5, 0.5, 1, 1)` over genes `v2, v3, X, Y`, where X and Y touch no reaction. Of 6 placements only the observed one gives 7, so `p = 1/6`.

Dynamic step: `B = 0.1`, `g = 0.5`, `Su = 10`, `Sc = 10`, `dt = 1`. Expect `B = 0.1649` and `Sc = 8.7026`. The printed formula gives 1.297, and a plain Euler step gives 9.0.

Overshoot: `B = 0.5`, `Sc = 1`, `dt = 1`, maximum uptake 10, and `g = 0.1 * Su`. Then `Su = 2`, `g = 0.2` and `Sc = -0.107`. The substrate runs out at `t = 0.912`.

## Source

Slides: coupling expression with metabolism, modeling with expression data, mycolic acid, significance and specificity, predicting nutrient source, ranking nutrients, other approaches. Book chapter 23: quasi steady state p372 to 373, Boolean regulation p373 to 375, expression as upper bound p375, mycolic acid predictions p375 to 376, nutrient prediction p376 to 378, Becker and Shlomi p379. Same in `Lecture_20_Metabolic_Pathways` sections 4.3 to 5.
