# Debugging EM, Gibbs and ports

## When this matters

- A rewrite gives a different matrix, score or site list from the original tool.
- `Z` or scores are NaN, zero or infinite.
- Results change between runs, or never change across starts.
- Writing tests for a motif search.

## Decisions

### Numerics

| Situation                       | Choice                                                                       | Reason                                                                 |
| ------------------------------- | ---------------------------------------------------------------------------- | ---------------------------------------------------------------------- |
| Computing `Z`                   | Use window odds `r_ij`, not whole-sequence probabilities                     | The shared background product cancels, and the raw product underflows. |
| ZOOPS no-site term              | `1 - gamma` against `lambda * sum r`                                         | It is the same cancellation.                                           |
| Wide motifs or protein alphabet | Sum log odds and normalize with log-sum-exp (beyond course)                  | Odds themselves can overflow or underflow.                             |
| Order-`k` background            | Pin down whether flank bases condition the window and the `k` bases after it | The simple cancellation is exact only for order 0 (beyond course).     |

In float64, `0.25^538` is exactly 0. A port that multiplies over the whole sequence returns 0/0 from about that length.

### Gibbs sweep

1. Choose random starts.
2. Remove one sequence.
3. Build the matrix from the other sites, with pseudocounts.
4. Weight each start of the removed sequence by its window odds.
5. Sample one start in proportion to the weights.
6. Repeat over sequences.

There is no fixed point to converge to. Keep the best-scoring set of starts, scored by summed log odds over all sites, or average samples after a burn-in with thinning. The lecture's example keeps every 100th sample.

### Comparing a port with its reference (beyond course)

| Stage                          | Compare                                 | Likely cause of a difference                                 |
| ------------------------------ | --------------------------------------- | ------------------------------------------------------------ |
| Input                          | Window count, skipped `N` bases, strand | Off-by-one, ambiguity handling, reverse complement           |
| Background                     | The four or `4^(k+1)` values            | Training set, order, strand merging, pseudocounts            |
| One E-step from a fixed matrix | `Z` per start                           | Missing background, wrong prior, underflow                   |
| One M-step from fixed `Z`      | Counts, then probabilities              | Column offset, pseudocounts, background count                |
| Full EM                        | Final matrix and likelihood             | Start choice, tie order, stopping threshold                  |
| Gibbs                          | Distribution over many seeds            | RNG stream and draw order. Exact parity needs both to match. |

Compare from the top. Fix the first stage that differs before looking further.

## Pitfalls

| Failure                                                                     | How to detect it                                                                                                                   |
| --------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| Loop over `L - W` or `L` starts                                             | Plant a motif as the last window and check that it is found.                                                                       |
| Column index shifted by one                                                 | The matrix from the true sites does not put its peak on the planted word.                                                          |
| Gibbs keeps the removed sequence's site in the matrix                       | Column counts sum to `N + 4d`, not `N - 1 + 4d`.                                                                                   |
| Argmax where sampling belongs                                               | Different seeds with the same initial starts give identical traces.                                                                |
| Sampling from motif probability alone                                       | Fails the skewed-background check in [SKILL.md](../SKILL.md).                                                                      |
| Test asserts the plain log-likelihood never falls                           | It can fall with pseudocounts. In 500 small random problems it fell in 219. The penalized objective fell in none.                  |
| Likelihood omits `sum log p0` while the background is re-estimated          | The tracked value falls although EM is correct.                                                                                    |
| One `lambda` reused across sequences of different lengths                   | `gamma = (L_i - W + 1) lambda` then differs per sequence. The course formulas assume one length, so check what the reference does. |
| One EM start                                                                | Rerun from several starts and compare final likelihoods.                                                                           |
| Stopping on matrix change below a threshold that differs from the reference | Iteration counts differ on the same start.                                                                                         |
| Gibbs locked on a shifted register of the motif (beyond course)             | Shift all sites by 1 to 3 bases and see whether the score rises.                                                                   |
| Overlapping TCM windows counted as separate sites                           | A run such as `AAAAAAAA` yields several overlapping sites.                                                                         |

## Verify on a toy case

### One E-step

`X = GCTGTAG`, uniform background, and the matrix in [model and search](occurrence-model-and-search.md).

| start | window | motif probability | odds  | OOPS `Z` |
| ----- | ------ | ----------------- | ----- | -------- |
| 1     | GCT    | .006              | 0.384 | .046875  |
| 2     | CTG    | .048              | 3.072 | .375     |
| 3     | TGT    | .002              | 0.128 | .015625  |
| 4     | GTA    | .012              | 0.768 | .09375   |
| 5     | TAG    | .060              | 3.840 | .46875   |

Greedy picks start 5. Gibbs picks start 2 in 37.5% of draws.

### One Gibbs step

The other sequences have sites `CAG` and `CTG`. The removed sequence is `GCAGT`. Use pseudocount 1 per base and a uniform background. The columns are:

| base | k=1 | k=2 | k=3 |
| ---- | --- | --- | --- |
| A    | 1/6 | 1/3 | 1/6 |
| C    | 1/2 | 1/6 | 1/6 |
| G    | 1/6 | 1/6 | 1/2 |
| T    | 1/6 | 1/3 | 1/6 |

Window odds for `GCA`, `CAG` and `AGT` are 0.296, 5.333 and 0.296. The sampling probabilities are .05, .90 and .05.

## Sources

- E-step, background cancellation in the Gibbs weight: Lecture 11 slides 4 and 10; scribe notes p. 8; book pp. 258-260.
- Gibbs steps, pseudocounts, leave-one-out, burn-in and thinning: slides 9-10; book p. 259.
- Sensitivity to starts, convergence threshold: slides 5; book p. 259.
- The toy E-step reuses the slide example on slides 4-5.
- Underflow and objective behaviour were checked by running code, not taken from the course.
