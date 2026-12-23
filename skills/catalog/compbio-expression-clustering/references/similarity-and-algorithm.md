# Similarity and algorithm choice

## When this matters

- Choosing a distance, scaling, clustering method, linkage or cut height.
- Reviewing a heatmap or dendrogram that supports a biological claim.
- Explaining why clusters track expression level, batch or sample order instead of biology.

## Decisions

| Situation                                                | Choice                                                                                | Reason                                                          |
| -------------------------------------------------------- | ------------------------------------------------------------------------------------- | --------------------------------------------------------------- |
| Two-condition or reference-based measurements            | log(test/reference)                                                                   | A fold change up and down then has equal size                   |
| The question is shared pattern across conditions         | Standardize each gene to mean 0 and sd 1, or use correlation distance (beyond course) | Euclidean distance on unscaled values is dominated by magnitude |
| The question is absolute level                           | Keep magnitude, do not standardize rows                                               | Standardizing removes the thing you are asking about            |
| A gene is flat across all conditions                     | Filter it or handle it before standardizing (beyond course)                           | Its sd is 0, and otherwise noise is scaled to unit variance     |
| Raw RNA-seq counts                                       | Normalize library size and stabilize variance first (beyond course)                   | Depth and the mean-variance trend otherwise drive distances     |
| Compact, similar-size, round clusters and a defensible K | k-means                                                                               | These are its model assumptions                                 |
| Points that sit between clusters                         | Soft memberships or a mixture model                                                   | A hard label hides the ambiguity                                |
| Elongated clusters or unequal spread or size             | Gaussian mixture with covariances and priors fit by EM                                | k-means has no covariance or priors                             |
| Similarity exists at several levels, or K is unknown     | Hierarchical clustering                                                               | It yields clusters at every level and defers the cut            |
| Objects with no usable metric, such as arbitrary strings | Do not use k-means                                                                    | It needs distances and a centroid                               |
| Many noisy or high-dimensional variables                 | Reduce dimensions or weight variables first                                           | Distances lose contrast and noise enters each one               |
| Labels already exist                                     | [Classifier evaluation](classifier-evaluation.md)                                     | Clustering ignores the labels                                   |

### Linkage

| Linkage         | Distance between clusters X and Y    | Note                                                                                |
| --------------- | ------------------------------------ | ----------------------------------------------------------------------------------- |
| Single          | Smallest point-to-point distance     | One bridge point can chain two groups                                               |
| Complete        | Largest point-to-point distance      | Favors tight groups, sensitive to one outlier                                       |
| Average (UPGMA) | Mean of all point-to-point distances | Also used to build trees, see [phylogenetics](../../compbio-phylogenetics/SKILL.md) |
| Centroid        | Distance between the two means       | Merge heights can go down (beyond course)                                           |

The chaining, tightness and outlier notes are (beyond course). No linkage is correct in general. State the one you used and check that the claim survives a second one.

## Pitfalls

- **Magnitude mistaken for function.** Detect it by coloring clusters by mean expression. If clusters are ordered by level and the question was pattern, rescale.
- **Another signal dominates.** Batch, degradation, probe effects or exon and intron differences can cluster. Detect it by coloring the sample dendrogram by batch, date and lane (beyond course).
- **Cut height read as fact.** Two points that are close can fall in different clusters at a given cut. Detect it by moving the cut and listing which members change.
- **Heatmap adjacency read as similarity.** A tree with n leaves can be drawn in 2^(n-1) leaf orders. Read the merge height that joins two leaves, not their screen distance. Optimal leaf ordering changes the drawing, not the merges.
- **Wrong axis standardized.** Row and column standardization answer different questions. Detect it by printing row means and column means after scaling.

## Verify on a toy case

Three genes over 4 conditions: A = (1,2,3,4), B = (10,20,30,40), C = (4,3,2,1).

| Pair | Euclidean      | Pearson r | 1 - r | Squared Euclidean after z-score, population sd | Same, sample sd |
| ---- | -------------- | --------- | ----- | ---------------------------------------------- | --------------- |
| A, B | 49.295 (√2430) | 1         | 0     | 0                                              | 0               |
| A, C | 4.472 (√20)    | -1        | 2     | 16                                             | 12              |

Unscaled Euclidean puts A next to its mirror image C. Correlation and z-scored distance put A next to B. After z-scoring, squared distance is 2n(1-r) with population sd and 2(n-1)(1-r) with sample sd.

Linkage on the 1D points 0, 2, 5, 9:

| Linkage  | Merge heights         | Two-cluster cut                |
| -------- | --------------------- | ------------------------------ |
| Single   | 2, 3, 4               | {0,2,5} and {9}                |
| Complete | 2, 4, 9               | {0,2} and {5,9}                |
| Average  | 2, 4, then 6 or 6.667 | depends on the tie at height 4 |

At height 4, average linkage can join 5 with 9 or 5 with {0,2}. SciPy's `linkage` picks the second and ends at 6.667 (beyond course).

## Source

- log(T/R) expression matrix, biclustering, curse of dimensionality, confounding biological signals: book ch. 15 pp. 231-233; scribe notes sections 3.2 and 4.
- Per-gene mean 0 and sd 1 in the leukemia heatmap: 10B slides, "Results".
- k-means assumptions, covariance and priors, EM generalization: 10A slides "K-Means, Viterbi learning & EM"; book pp. 235-236.
- Need for a metric, noise, PCA and variable weighting: book p. 237.
- Hierarchical algorithm, cut levels, linkage definitions, optimal leaf ordering, UPGMA: 10A slides "Hierarchical clustering" and "Distance between clusters"; book pp. 237-238.
