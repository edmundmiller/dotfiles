# Validating motifs and sites

## When this matters

- Reviewing a claim that a motif regulates a gene set or a bound region set.
- Choosing background regions or control motifs for enrichment.
- Turning motif matches into target genes.
- Ranking many discovered motifs.

## Decisions

### What the claim needs

A high likelihood says the pattern recurs. It does not say the pattern is functional. Look for evidence the search did not use:

- Enrichment in co-regulated genes, tissue-specific genes, or genes of one complex.
- Overlap with experimental binding of the factor.
- Positional bias, such as toward the transcription start site.
- Depletion in coding sequence, or avoidance in ubiquitously expressed genes.
- A match to a known motif. It is supportive, not required, because known motifs can be incomplete or biased.

A motif found in a gene set cannot be validated by its enrichment in that same set.

### Enrichment

`fold = (sites in foreground / all sites) / (bases in foreground / all bases)`

| Situation                                           | Choice                                                 | Reason                                                               |
| --------------------------------------------------- | ------------------------------------------------------ | -------------------------------------------------------------------- |
| Co-regulated promoters                              | Background is all promoters                            | Intergenic or genome-wide background rewards any promoter-like word. |
| Bound regions                                       | Background is comparable unbound intergenic regions    | It matches the region type.                                          |
| Composition or conservation differs from background | Divide by the fold of control motifs                   | Controls share the bias, so the ratio removes it.                    |
| Small counts                                        | Report a binomial confidence bound, not the point fold | A few sites can give a large fold by chance.                         |
| Many motifs or words tested                         | Correct for the number tested (beyond course)          | The strongest of thousands looks significant by chance.              |

### Control motifs, from the course

1. Make 100 shuffles of the motif.
2. Keep shuffles whose genome match count is within 20% of the original's.
3. Sort them by similarity to known motifs and cluster them.
4. Take at most one per cluster, least similar first.

### Calling sites

| Situation                  | Choice                                                                                     | Reason                                                                            |
| -------------------------- | ------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------- |
| One genome                 | Require clusters of motif matches                                                          | It adds power but misses lone sites.                                              |
| Several genomes            | Score conservation with branch length score (BLS)                                          | It tolerates degeneracy, movement within a window and species that lost the site. |
| Choosing a BLS cutoff      | Use confidence, the fraction of sites above the cutoff that exceed the control expectation | The raw score depends on the motif's length and composition.                      |
| Sites must reflect binding | Combine with ChIP-seq                                                                      | Binding without function and conservation without measured binding both occur.    |

`confidence = signal / (signal + noise)`, where `signal + noise` is the number of motif matches above the cutoff and `noise` is the number expected from control motifs. For BLS itself use [evolutionary signatures](../../compbio-evolutionary-signatures/SKILL.md). For target networks use [regulatory networks](../../compbio-regulatory-networks/SKILL.md).

## Pitfalls

- Every match called a target. Short motifs match many places the factor does not bind. Detect it by comparing site counts with the number of bound regions.
- Composition bias. A GC-rich motif is enriched in any GC-rich foreground. Detect it with shuffled controls on the same foreground.
- Repeats in the foreground. Detect it by rerunning with repeats masked (beyond course).
- Redundant motifs reported as independent findings. Cluster them by sequence similarity first.
- Strand handling that differs between foreground and background. Count matches with the same rule in both.
- Gene set chosen after seeing the motif. Ask when and how the set was fixed.

## Verify on a toy case

### Enrichment

A motif has 1,000 sites genome-wide. The foreground holds 2% of bases and 60 sites.

- Fold is `(60 / 1000) / 0.02 = 3.0`.
- The 95% Wilson interval on 60 of 1,000 is .0469 to .0765, so the lower-bound fold is 2.34.
- With 6 of 100 sites the point fold is still 3.0, but the lower-bound fold is 1.39.
- A control motif with 40 of 1,000 sites in the foreground has fold 2.0. The corrected enrichment of the motif is `3.0 / 2.0 = 1.5`.

The course asks for a binomial confidence interval. The Wilson form is a choice made here, not by the course.

### Confidence

Of 1,000 motif matches, 40 pass the BLS cutoff. Control motifs pass at 1%, so 10 are expected. Confidence is `(40 - 10) / 40 = 0.75`.

### Multiple testing

There are `(4^8 + 4^4) / 2 = 32,896` distinct 8-mers when a word and its reverse complement count once. At `p < 0.001` about 33 pass by chance. A Bonferroni threshold at 0.05 is `1.5e-6`.

## Sources

- Validation evidence: book p. 261 and p. 269.
- Control motifs, BLS, confidence, enrichment and ChIP-seq comparison: book pp. 270-271.
- Motif clustering and the conservation ratio: book p. 269.
- Multiple testing is beyond the course. See [null model](../../compbio-principle-null-model/SKILL.md).
