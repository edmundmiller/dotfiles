# Matrix, background and information

## When this matters

- Writing or porting the step that turns sites or `Z` into a matrix.
- Choosing a background for discovery or scanning.
- A top motif is `AAAAAA` or `CACACA`.
- Comparing logos, information content or scores between two tools.

## Decisions

### M-step counts

- `n[c,k]` for `k >= 1` is the sum of `Z_ij` over all `i, j` where `X_i[j+k-1] = c`.
- `n[c,0]`, the background count, is the total count of `c` in the input minus `sum_k n[c,k]`.
- `p[c,k] = (n[c,k] + d[c,k]) / sum_b (n[b,k] + d[b,k])`, where `d` is the pseudocount.

| Situation                                                                | Choice                                                                | Reason                                                       |
| ------------------------------------------------------------------------ | --------------------------------------------------------------------- | ------------------------------------------------------------ |
| Few sites, or any zero count                                             | Add pseudocounts                                                      | A zero entry makes every window with that letter impossible. |
| Protein alphabet                                                         | Check the total pseudocount `4d` or `20d` against the number of sites | The prior can outweigh a small set of sites.                 |
| Prior evidence exists (conservation, accessibility, binding, expression) | Encode it as a prior on start positions                               | The lecture treats all of these as motif priors.             |

### Background

| Situation                                | Choice                                                         | Reason                                        |
| ---------------------------------------- | -------------------------------------------------------------- | --------------------------------------------- |
| Composition near uniform, no repeats     | Order 0                                                        | Four frequencies are enough.                  |
| Skewed GC, such as Plasmodium at 20% GC  | Frequencies from the organism or matched regions               | A uniform background overrates A and T words. |
| Low-complexity repeats win               | Higher-order Markov background, up to order 3 in the course    | It explains `CACACA` as background.           |
| Scanning results must match another tool | Match its order, training set, strand merging and pseudocounts | Each one changes every score (beyond course). |

### Which information measure

| Quantity              | Formula per column    | Use                                                       |
| --------------------- | --------------------- | --------------------------------------------------------- |
| Entropy `H`           | `-sum p log2 p`       | Uncertainty, 0 to 2 bits for DNA.                         |
| Information content   | `2 - H`               | Logo stack height under a uniform background.             |
| Letter height         | `p[c] * stack height` | Logo letters.                                             |
| Relative entropy (KL) | `sum p log2(p / p0)`  | Skewed background. Never negative, and can exceed 2 bits. |
| `H(p0) - H(p)`        | Entropy difference    | Avoid it. It goes negative under a skewed background.     |

KL is not symmetric, so it is not a distance, although the book calls it one. State which measure and which background a logo or threshold uses.

## Pitfalls

- Background counts include motif positions. Detect it by checking `sum_c n[c,0] = total bases - W * sum Z`.
- Window score without background. See the `AAA` and `GGG` check in [SKILL.md](../SKILL.md).
- Comparing information content across widths or backgrounds. The sum grows with `W`. Compare only at equal width and background.
- Repeats as motifs. Detect them by scanning shuffled or intergenic control sequence. A repeat also hits there.
- Log base. Bits need log base 2. Natural log gives nats, which are the bit values times 0.693.
- Source formulas. The slides and book print the information content with garbled signs. Use `2 + sum p log2 p`.

## Verify on a toy case

### M-step

`W = 3`, pseudocount 1 per base.

| Sequence | `Z` at starts 1 to 4 |
| -------- | -------------------- |
| `ACAGCA` | .1 .7 .1 .1          |
| `AGGCAG` | .4 .1 .1 .4          |
| `TCAGTC` | .2 .6 .1 .1          |

Counts before pseudocounts, then probabilities after them:

| base | n0  | n1  | n2  | n3  | p0   | p1   | p2   | p3   |
| ---- | --- | --- | --- | --- | ---- | ---- | ---- | ---- |
| A    | 3.1 | 0.7 | 1.7 | 0.5 | .315 | .243 | .386 | .214 |
| C    | 2.5 | 1.7 | 0.5 | 0.3 | .269 | .386 | .214 | .186 |
| G    | 1.8 | 0.4 | 0.7 | 2.1 | .215 | .200 | .243 | .443 |
| T    | 1.6 | 0.2 | 0.1 | 0.1 | .200 | .171 | .157 | .157 |

The background denominator is `9 + 4` and each motif column denominator is `3 + 4`. The slide's third column (.39 .21 .44 .16) sums to 1.2 and is wrong.

### Information under background A .4, C .1, G .1, T .4

| Column (A, C, G, T) | `2 - H` | KL    | `H(p0) - H(p)` |
| ------------------- | ------- | ----- | -------------- |
| 1, 0, 0, 0          | 2.000   | 1.322 | 1.722          |
| 0, 0, 1, 0          | 2.000   | 3.322 | 1.722          |
| .4, .1, .1, .4      | 0.278   | 0.000 | 0.000          |
| .25 each            | 0.000   | 0.322 | -0.278         |

The slide's entropy example (.1, .1, .1, .75 giving 0.63 bits) sums to 1.05. For .1, .1, .1, .7 the entropy is 1.357 bits and `2 - H` is 0.643.

### Background order

With uniform order 0, `P(AAAA) = 0.25^4 = 0.0039`. With `P(A) = 0.25` and `P(A|A) = 0.4`, order 1 gives `0.25 * 0.4^3 = 0.016`. The log-odds of an `AAAA` site falls by 2.03 bits.

## Sources

- M-step counts, pseudocounts and worked example: Lecture 11 slides 5; book pp. 258-259.
- Zero entries and pseudocounts: scribe notes p. 6; book p. 258.
- Background order, repeats, motif priors: slides 8-9.
- Entropy, information content, logos, KL, Plasmodium: slides 11-13; scribe notes pp. 11-12; book pp. 264-266.
- Score conventions: [log-odds scores](../../compbio-principle-log-odds-scores/SKILL.md) and [null model](../../compbio-principle-null-model/SKILL.md).
