# Scores and parameters

## When this matters

- Choosing a substitution matrix, match and mismatch values or gap penalties.
- Reviewing a score threshold or a claim of homology.
- Comparing hits across tools, parameter sets or genomes with different composition.
- Porting code that builds or reads a matrix.

## Rules

A substitution score is a log-likelihood ratio between a related model `R` and an
unrelated model `U`, summed over independent aligned positions.

```
s(a,b) = log( p_ab / (q_a * q_b) )
score  = sum of s(x_i, y_i) = log( P(x,y|R) / P(x,y|U) )
```

`p_ab` is the frequency of the pair in trusted related sequences. `q_a` is the
background frequency of `a`.

| Situation                                                     | Choice                                          | Reason                                                    |
| ------------------------------------------------------------- | ----------------------------------------------- | --------------------------------------------------------- |
| DNA expected near 75% identity                                | +1 / -1 (beyond course numbers)                 | The ratio fixes the identity the scores are tuned for     |
| DNA expected near 95% identity                                | +1 / -2 (beyond course numbers)                 | A stronger mismatch penalty favors close matches          |
| DNA expected near 99% identity                                | +1 / -3 (beyond course numbers)                 | Nearly every mismatch is treated as unrelated             |
| Protein search                                                | A BLOSUM or PAM matrix that fits the divergence | Its `p_ab` came from related proteins                     |
| Low BLOSUM number or high PAM number (beyond course)          | More distant relatives                          | The two series count in opposite directions               |
| Transitions more common than transversions in your data       | Penalize transitions less                       | The course matrix uses -0.5 for A/G and C/T, -1 otherwise |
| Substitution is directional, such as CpG decay or damaged DNA | Do not assume `s(a,b) = s(b,a)`                 | Symmetry is a modeling choice, not biology                |
| Composition is far from the matrix background                 | Recompute or adjust `s` with the right `q`      | A match on a common residue is weaker evidence            |

The identity figures assume uniform background and no gaps. Recompute them by
solving `sum q_a q_b exp(L*s(a,b)) = 1` for `L > 0`. The target pair frequencies
are `q_a q_b exp(L*s(a,b))`.

Gap penalties have no matching derivation in the course. Take them from the pair
the tool documents for that matrix, and treat a change as a new model that needs
its own validation (beyond course).

## Pitfalls

| Failure                                                                                                                    | How to detect it                                                                            |
| -------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------- |
| Log-odds read as the probability of homology. A posterior also needs a prior. The course wording suggests otherwise        | 10 bits is a likelihood ratio of 1024. With prior odds of 1e-6 the posterior is about 0.001 |
| Expected score under background is zero or positive, so local alignments run on through unrelated sequence (beyond course) | Compute `sum q_a q_b s(a,b)`. It must be negative                                           |
| Low-complexity or biased sequence yields high scores                                                                       | Shuffle each sequence, keep composition, realign. Real signal drops                         |
| Raw scores compared across matrices or scales                                                                              | Rescale both to bits, or compare E-values from the same database size (beyond course)       |
| Longer sequences pass a fixed threshold by chance                                                                          | Plot the best shuffled score against length                                                 |
| Natural log, log2 and half-bit scales mixed                                                                                | Recompute one matrix cell from `p` and `q` and compare                                      |
| Best hit treated as the ortholog                                                                                           | Paralogs share ancestry too. Check by reciprocal search or a tree                           |

The course lists statistical significance as a topic but the notes give no
method. Use the E-value your search tool reports for its supported scoring
systems, or build an empirical null by shuffling (beyond course). See
[null model](../../compbio-principle-null-model/SKILL.md).

## Verify on a toy case

Define a joint model: with probability `t` the two bases are identical by
descent, otherwise they are independent draws from `q`.

```
p_aa = t*q_a + (1-t)*q_a*q_a        p_ab = (1-t)*q_a*q_b
```

Take `t = 11/15`, which gives 80% identity under uniform `q`.

Uniform `q = 0.25`:

- `p_aa = 0.2`, `p_ab = 1/60`.
- Match = `log2(3.2)` = **+1.678 bits**. Mismatch = `log2(4/15)` = **-1.907 bits**.
- Expected score between unrelated bases = **-1.011 bits**.

AT-rich `q_A = q_T = 0.4`, `q_C = q_G = 0.1`, same `t`:

- `s(A,A)` = **+1.070 bits**. `s(G,G)` = **+2.926 bits**.

| 20 identical positions | Uniform matrix | AT-rich matrix |
| ---------------------- | -------------- | -------------- |
| All A                  | 33.6 bits      | 21.4 bits      |
| All G                  | 33.6 bits      | 58.5 bits      |

A uniform matrix overstates the A run by 12 bits in this genome.

Ratio check: for +1/-1 with uniform `q`, `L = ln 3` solves the equation, and
target identity is `4 * (1/16) * 3 = 0.75`.

## Source

- Likelihood ratio and `s(a,b) = log(p_ab/(q_a q_b))`: book pp. 58-61; `2010_lec3` section 4.
- Probability wording to distrust: book p. 59; lecture 3 slides "What should the alignment score represent?".
- Transition and transversion matrix: lecture 2 slides "Formulation 4"; book pp. 30-31.
- Symmetry and time reversibility: book pp. 27-28.
- Orthologs and paralogs: book p. 41.
