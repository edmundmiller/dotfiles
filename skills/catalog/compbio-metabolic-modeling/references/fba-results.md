# FBA results

## When this matters

Choosing an objective, reading predicted growth or essentiality, comparing with knockout screens or chemostat data, or explaining why two solvers or two ports return different fluxes.

## Rules

| Situation                             | Choice                                                                          | Reason                                                                                                      |
| ------------------------------------- | ------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| Predicting microbial growth           | Biomass objective                                                               | The organism is assumed to maximize growth, which is an assumption to state.                                |
| Asking about capacity for one product | Maximize that product (e.g. mycolates)                                          | Perturbation effects on capacity are informative even if the cell does not maximize it.                     |
| Writing the biomass objective         | One drain reaction that consumes all precursors in fixed ratio (beyond course)  | The slide writes a weighted sum of fluxes and assumes the fluxes stay matched. Independent fluxes will not. |
| Negative biomass coefficient          | Treat as produced                                                               | The slide's E. coli list has NADH at -3.547.                                                                |
| Optimum found                         | Report value, then flux ranges                                                  | The optimum can be an edge or face, not one vertex.                                                         |
| Gene knockout                         | Close every reaction the gene disables                                          | One gene can remove several reactions.                                                                      |
| Isozymes or complexes (beyond course) | Evaluate the gene rule: OR keeps the reaction if any gene remains, AND does not | Deleting a column per gene calls isozymes essential.                                                        |
| Calling a knockout lethal             | Mutant over wild-type growth is 0, with a stated numeric tolerance              | The slides use `Zmutant/Z = 0` for no growth, anything else is growth.                                      |
| Essentiality claim                    | State the medium                                                                | A gene such as `fbp` is essential without glucose and dispensable with it.                                  |
| Comparing with experiment             | Fix measured or controlled uptake as input, predict other fluxes and growth     | Bounds fitted to the outcome you then "predict" make the test circular.                                     |
| Judging agreement                     | Confusion matrix or residuals against a baseline                                | Galagan cautions that "good agreement" is hard to judge without the significance of residuals.              |

## Pitfalls

- **Comparing flux vectors across solvers.** Simplex and interior-point can return different optimal points. Detect: the objective matches but fluxes differ. Compare ranges instead.
- **Parsimony does not always resolve it.** Minimizing total flux (beyond course) removes loops but leaves equal-length parallel routes. Detect: ranges stay wide after the second optimization.
- **Weighted-sum biomass.** The LP fills the cheapest precursor and skips the rest. Detect: some precursor drain is 0 while the objective is positive.
- **Infeasible reported as lethal.** A forced flux such as a maintenance lower bound makes a knockout infeasible rather than 0 (beyond course). Detect: check solver status before reading the value.
- **Errors read as noise.** Model and experiment disagreements point to gaps. In the E. coli study the causes included blocked stable RNA synthesis (`fba`), a toxic intermediate (`tpi`) and regulation (`aceEF`, `eno`, `pfk`, `ppc`). FBA models none of these.
- **Unlabeled confusion matrix.** Write which axis is in vivo. The slide's extracted text does not make it unambiguous.

## Verify on a toy case

Parallel routes, using the network in [stoichiometric model](stoichiometric-model.md) with `vin <= 10`, `v2 <= 6`, `v3 <= 8`.

- Maximum `vout = 10`.
- Ranges at that optimum: `v1` and `v2` are `[2, 6]`, `v3` is `[4, 8]`, `v4` is `[0, 996]`, `v5` is `[4, 1000]`.
- Every split `v1 = a`, `v3 = 10 - a` has total flux 40 when `v4 = 0`, so parsimony picks no winner.
- Knockouts: `v1` or `v2` gives 8, `v3` or `v5` gives 6, `v4` gives 10, `v2` with `v5` gives 0 (lethal).

Biomass encoding. Uptake of S is at most 10. `r1: S -> A`, `r2: 2 S -> B`, biomass needs `1 A + 1 B`.

- Biomass reaction: maximum `10/3 = 3.333`, with `r1 = r2 = 3.333`.
- Weighted sum of separate A and B drains: maximum 10, with A = 10 and B = 0.

E. coli knockout counts from the slides are 36 and 32 concordant, 2 and 9 discordant. Agreement is `68/79 = 86.1%`. Always guessing the majority in vivo class scores 52% or 57%, depending on which axis is in vivo.

## Source

Slides: linear programming, optimizing E. coli growth, FBA summary, in silico deletion analysis, mutant phenotypes, "what do the errors tell us". Book chapter 23: LP and objectives p369 to 370 (mycolate example), knockouts p370, E. coli 86% p370, quantitative predictions, residual caution and `fbp` p371. Same in `Lecture_20_Metabolic_Pathways` sections 3.4 to 4.2. Data: Edwards and Palsson 2000, PNAS 97(10).
