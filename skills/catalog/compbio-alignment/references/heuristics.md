# Heuristics

## When this matters

- A search returns no hit or a weaker hit than expected.
- Tuning word size, thresholds, masking or band width.
- Replacing exact DP with a faster method.
- Reviewing a multiple alignment or a conclusion drawn from one.

## Rules

A heuristic score is a lower bound on the exact score under the same model. Name
what each step can lose before you accept its output.

| Step                                   | What it can lose               | Choice when recall matters                                                   | Reason                                                    |
| -------------------------------------- | ------------------------------ | ---------------------------------------------------------------------------- | --------------------------------------------------------- |
| Band of radius `k` around the diagonal | Paths that leave the band      | Full DP on a sample, then set `k` from observed offsets                      | A good score inside the band proves nothing about outside |
| Exact seed of length `W`               | Hits with no exact run of `W`  | `W <= floor(n/(x+1))` for `n` columns with `x` mismatches                    | That run length is the most you can guarantee             |
| Neighborhood threshold `T`             | Distant words                  | Lower `T` for distant species                                                | Higher `T` is faster and less sensitive                   |
| Extension drop-off `X`                 | Matches beyond a weak stretch  | Raise `X` together with looser `W` and `T`                                   | A tight `X` wastes the extra seeds                        |
| Two-hit seeding                        | Regions with only one seed     | Use two short words, not one long word                                       | The course reports more sensitivity at equal speed        |
| Spaced seed or comb                    | Differs by pattern             | For coding DNA, skip third codon positions (`110110110`)                     | Those positions are less conserved                        |
| Low-complexity or frequent-word filter | True hits in repeats           | Rerun unmasked when the query is repetitive                                  | The filter removes seeds by design                        |
| Progressive multiple alignment         | The optimal multiple alignment | Vary guide tree and input order, or use iterative refinement (beyond course) | A gap placed early stays                                  |

Exact multiple alignment grows as `O((2n)^k)` for `k` sequences, with 7
predecessor moves per cell for three sequences. That is why progressive methods
are used.

For proteins, profile methods such as PSI-BLAST find more distant relatives than
one pairwise pass. See [HMMs](../../compbio-hmm/SKILL.md).

## Pitfalls

| Failure                                                    | How to detect it                                              |
| ---------------------------------------------------------- | ------------------------------------------------------------- |
| "No hit" reported as "no homolog"                          | Rerun the missed case with full Smith-Waterman                |
| A stable score across band widths taken as optimal         | Toy 2 is stable for `k = 0, 1, 2` and wrong                   |
| A path that stays off the band edge taken as optimal       | Toy 2 has offset 0 at `k = 2` and is still wrong              |
| Global band narrower than the length difference            | The end cell is unreachable. Require `k >= abs(m-n)`          |
| Sensitivity estimated with random mutations only           | Real mismatches cluster. Measure on real pairs too            |
| "100 bp at 90% identity has an exact run of 10"            | The scribe notes and book say this. The guarantee is 9        |
| Simulated recall computed against the heuristic's own hits | The denominator must come from exact DP or from planted truth |

## Verify on a toy case

### Toy 1: seed guarantee

`n = 100` columns with 10 mismatches at positions 10, 20, ..., 100 leaves 90
matches in runs of length **9**. A seed of `W = 10` or `W = 11` finds nothing.
`n = 9` with 2 mismatches guarantees a run of **3**.

### Toy 2: band

`S = TTTGACCAGT`, `T = GACCAGTTTT`, match +1, mismatch -1, gap 2, global.

| Band radius | 0   | 1   | 2   | 3   | Full |
| ----------- | --- | --- | --- | --- | ---- |
| Score       | -6  | -6  | -6  | -5  | -5   |

The exact alignment shifts by 3, keeps 7 matches and pays for 6 gap bases.

### Toy 3: random combs

A comb samples `k = 4` positions with replacement. Sequences are `s = 7/9`
identical with independent mismatches. One comb misses with probability
`1 - s^k` = **0.634**. Independent combs miss with that value to the power `l`:
**0.102** at `l = 5` and **0.065** at `l = 6`. The slides say below 10% at
`l = 5`, which comes from rounding.

## Source

- Banded DP and its lower bound: lecture 2 slides "Bounded Dynamic Programming"; book pp. 37-39 and p. 49.
- BLAST steps, `W`, `T`, `X`: `2010_lec3` section 3.1; book pp. 54-56.
- Pigeonhole formula `n/(n-t+1)` for `t` identities: lecture 3 slides "Why BLAST works(1)". The run of 10 claim: `2010_lec3` section 3, book p. 54.
- Two-hit, combs, random projections, filtering, PSI-BLAST: book p. 56; lecture 3 slides "Extensions to the basic algorithm".
- Clustered mutations: `2010_lec3` section 3.
- Multiple alignment: book pp. 39-42.
