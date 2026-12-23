# Cluster validity

## When this matters

- Choosing or defending K or a cut height.
- A report says clusters are subtypes, modules or regulons.
- A gene's function is inferred from its cluster, or a cluster is called enriched for a category.

## Decisions

| Situation                                    | Choice                                                                  | Reason                                                    |
| -------------------------------------------- | ----------------------------------------------------------------------- | --------------------------------------------------------- |
| Picking K                                    | Plot cost against K, then require a penalty, stability or annotation    | Cost always improves with K                               |
| No outside annotation yet                    | Recluster random subsets and keep clusters that recur                   | Real structure should survive resampling                  |
| Doubt that any structure exists              | Run the same pipeline on permuted or structureless data (beyond course) | The method returns clusters for any input                 |
| Annotated categories exist                   | Hypergeometric upper tail for each cluster and category                 | It asks how often a random set of this size does as well  |
| Many clusters and categories                 | Correct for the number of tests, by Bonferroni or FDR (beyond course)   | Small p-values appear by chance across many tests         |
| Function of an unknown gene from its cluster | Report it as a hypothesis, then seek independent evidence               | Co-expression is guilt by association                     |
| Co-regulation claim                          | Look for shared promoter motifs or binding                              | Similar expression may, not must, imply shared regulation |

For motifs see [motif discovery](../../compbio-motif-discovery/SKILL.md). For edges between regulators and targets see [regulatory networks](../../compbio-regulatory-networks/SKILL.md).

## Enrichment inputs

N items in the universe, p of them in the category, a cluster of k items with r in the category.

P(X ≥ r) = Σ from m = r to min(p,k) of C(p,m) C(N-p, k-m) / C(N,k)

- N is the set of items that were clustered, after filtering. See [null model](../../compbio-principle-null-model/SKILL.md).
- p is counted inside that same universe.
- In SciPy, call `hypergeom.sf(r - 1, N, p, k)` (beyond course).

## Pitfalls

- **Off by one in the tail.** The slide says "at least r", the 2015 text says "more than r". Use at least r. Detect it with the toy case below.
- **Genome as universe.** Using all genes when only expressed or filtered genes were clustered shrinks p-values. Detect it by checking N against the matrix row count.
- **Circular evidence.** Testing genes for differences between clusters that were built from those genes gives tiny p-values on noise (beyond course). Validate on held-out data or an outside measurement.
- **Stability measured on labels.** Raw label agreement can be 0 for identical partitions. Compare pairs.
- **Stable but uninteresting.** A batch effect survives resampling. Stability does not replace a check against known technical variables.

## Verify on a toy case

**Cost against K.** Points 0, 1, 5, 6. Optimal within-cluster sum of squares:

| K    | 1   | 2   | 3   | 4   |
| ---- | --- | --- | --- | --- |
| Cost | 26  | 1   | 0.5 | 0   |

**Structureless data also improves.** Points 0 through 7, evenly spaced. K = 1 costs 42. K = 2 costs 10, a 76% drop with no groups in the data. Compare any drop against what such data gives.

**Enrichment.** N = 20, p = 5, k = 4, r = 3.

- P(X ≥ 3) = (10·15 + 5·1) / 4845 = 155/4845 = 0.03199.
- P(X > 3) = 5/4845 = 0.00103. This is the off-by-one result.
- Changing only the universe to N = 200 gives 1955/64684950 = 3.02e-5, about 1000 times smaller.
- With 10 clusters and 100 categories, the Bonferroni threshold at 0.05 is 5e-5. The correct value 0.032 does not pass it. The inflated value does.

**Partition agreement.** Labels [0,0,1,1] and [1,1,0,0] agree on 0 of 4 labels and 6 of 6 pairs.

## Source

- Choosing K with a complexity penalty, overfitting, K equal to the number of points: 10A slides "But How Many clusters?"; book ch. 15 p. 234.
- Robustness by subsampling, category enrichment, goal-dependent evaluation: 10A slides "Evaluating Cluster Performance"; book p. 238.
- Hypergeometric tail: 10A slides "Evaluating clusters"; book pp. 238-239.
- Guilt by association and possible common regulation: 10A slides "Applications of clustering genes"; scribe notes section 2; book p. 229.
