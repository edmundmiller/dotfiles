---
name: compbio-motif-discovery
description: Reviews, ports and debugs regulatory motif work (PWM, background, EM/MEME, Gibbs, OOPS/ZOOPS/TCM, information content, enrichment). Use when running or porting HOMER, MEME or a PWM scanner, when motifs look like repeats or differ between runs, on NaN or underflow, or when judging whether a motif is real.
---

# Motif discovery

This lens settles which motif model fits the input, whether the code computes that model, and whether a reported motif or site is evidence of anything.

## Write down the model first

Name each item before coding, porting or judging:

- Input: sequences `X_i` of length `L_i`, how they were selected, and the alphabet.
- Width `W`. Each sequence has `L_i - W + 1` start positions.
- Occurrence model: exactly one site per sequence (OOPS), zero or one (ZOOPS), or zero or more (TCM).
- Motif matrix `p[c,k]` (the PWM). Columns are independent and the width is fixed.
- Background `p0`: its Markov order and the sequences it was estimated from.
- Strand: one strand or both.

The window odds of start `j` are `r_ij = product over k=1..W of p[c,k] / p0[c]`, where `c = X_i[j+k-1]`. Every posterior comes from these odds:

| Model | `Z_ij`, the probability that a site starts at `j`                                    |
| ----- | ------------------------------------------------------------------------------------ |
| OOPS  | `r_ij / sum_j r_ij`                                                                  |
| ZOOPS | `lambda r_ij / (1 - gamma + lambda sum_j r_ij)`, with `gamma = (L_i - W + 1) lambda` |
| TCM   | `lambda r_ij / (1 - lambda + lambda r_ij)`, each window on its own                   |

EM averages over `Z`. Gibbs samples one start from it. Greedy takes the maximum.

## Route by question

- Do the occurrence model and search method fit this input? [Model and search](references/occurrence-model-and-search.md)
- Are the matrix, pseudocounts, background or information values right? [Matrix, background and information](references/matrix-background-and-information.md)
- Why does a run or port disagree, return NaN, or get stuck? [Debugging EM, Gibbs and ports](references/debug-em-gibbs-ports.md)
- Is this motif, site or enrichment real? [Validating motifs and sites](references/validate-motifs-and-sites.md)

Read the one guide whose answer could change the decision.

Related lenses: [null model](../compbio-principle-null-model/SKILL.md), [log-odds scores](../compbio-principle-log-odds-scores/SKILL.md), [generative model first](../compbio-principle-generative-model-first/SKILL.md), [evolutionary signatures](../compbio-evolutionary-signatures/SKILL.md) for conservation-based discovery, [expression clustering](../compbio-expression-clustering/SKILL.md) for how the input gene set was built.

## Non-negotiable checks

- Window count. Each sequence yields `L - W + 1` values of `Z`. They sum to 1 under OOPS and to at most 1 under ZOOPS.
- Background in the score. Sites are ranked by window odds, not by motif probability alone. With background A .4, C .1, G .1, T .4 and the column A .5, C .1, G .3, T .1 repeated three times, `GGG` (odds 27) beats `AAA` (odds 1.95).
- Numerics. A 600 bp sequence gives finite `Z` with no zero-divided-by-zero.
- EM progress. Under OOPS and ZOOPS with pseudocount `d`, `log-likelihood + d * sum(log p)` never falls between iterations. The plain log-likelihood may fall.
- Strand. For a double-stranded TF search with a strand-symmetric background, reverse-complementing the input gives the reverse-complement matrix from a reverse-complemented start.
- Stability. Several starts or seeds were run, and the report says how many reached the reported motif.
- Evidence. Enrichment is reported with counts, fold over a matched background or control motifs, and an interval or corrected p-value.

## Sources

- MIT 6.047/6.878 2010, Lecture 11 slides (`Lecture11_MotifDiscovery`, cited by handout page) and `lecture11_scribe_notes`.
- Course book (Fall 2015 compiled notes), chapter 17, pp. 254-266, and chapter 18, pp. 268-271. Page numbers are those in the page footers. The contents page numbers each page 2 lower.
- The slides and book contain errors. The references flag the ones that change a number or a decision.
