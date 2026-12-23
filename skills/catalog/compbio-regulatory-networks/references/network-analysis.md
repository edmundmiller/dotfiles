# Network analysis

## When this matters

- Reporting hubs, centrality, motifs, modules or predicted gene functions.
- Porting graph code that uses Laplacians, eigenvectors, SVD or matrix exponentials.
- A port gives a different partition or ranking from the reference.

## Which quantity answers the question

| Question                                 | Choice                                                                             | Reason                                                                       |
| ---------------------------------------- | ---------------------------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| Who has many partners                    | Degree (in and out kept separate if directed)                                      | direct count                                                                 |
| Who sits between groups                  | Betweenness                                                                        | a low-degree bridge can carry most shortest paths                            |
| Who reaches everyone fastest             | Closeness = 1 / sum of distances                                                   | uses all distances                                                           |
| Who is connected to well-connected nodes | Top eigenvector of A                                                               | neighbors' scores count                                                      |
| Path-aware similarity                    | Diffusion kernel K = exp(-beta L)                                                  | sums all paths, not only the shortest                                        |
| Hubs vs random graph                     | Compare degree distribution                                                        | power law has hubs, Erdos-Renyi is Poisson                                   |
| Is a subgraph a motif                    | Count against randomized networks                                                  | a motif means more than expected by chance. Preserve degrees (beyond course) |
| Dense groups, exact                      | Clique, or quasi-clique with 2E / (V(V-1)) >= gamma                                | maximum clique is NP-hard, so sample and prune                               |
| Two balanced-ish groups                  | Spectral: L = D - A, sign of the eigenvector of the second smallest eigenvalue     | relaxes the minimum cut s'Ls/4                                               |
| k groups                                 | k eigenvectors with smallest nonzero eigenvalues, then k-means, or MCL             | signs only give two groups                                                   |
| Split edges between groups               | Girvan-Newman, removing high edge betweenness (beyond course: the notes say node)  | bridges carry paths between modules                                          |
| Function of unlabeled genes              | Guilt by association: neighbor vote, iterative classification, relaxation labeling | labels are inferred jointly, not independently                               |
| Shared regulators as similarity          | Jaccard of regulator sets                                                          | size of intersection over union                                              |
| Low-rank structure                       | SVD or PCA, sparse PCA if loadings must name genes                                 | PCA mixes all variables                                                      |

## Pitfalls

- **Unmodelled degree bias.** High-degree nodes look important in every propagation score. Detect: correlate the score with degree.
- **Min cut without balance** isolates single nodes. Detect: print group sizes.
- **Eigenvector sign is arbitrary.** Detect: flip and compare. Fix a convention such as largest-magnitude entry positive.
- **Repeated eigenvalues** make individual eigenvectors non-unique. Detect: check eigen-gaps. Compare subspaces.
- **Disconnected graph** has one zero eigenvalue per component, so the "second" one is also 0. Detect: count components first.
- **Ties at zero** go to group 1 (`>= 0`) in the course rule. Detect: look for near-zero entries that flip with solver noise.
- **Element-wise exponential.** K needs the matrix exponential, with series terms (-beta L)^k / k!. Detect: every row of K sums to 1.
- **Diffusion read as steady state.** K is at finite beta. As beta grows it goes uniform on a connected graph.
- **Wrong SVD error norm.** For the rank-k truncation, sigma_(k+1) is the spectral norm error. The Frobenius error is sqrt(sum of sigma_i^2 for i > k). The notes state the first as the second.
- **Significance of singular values.** Judge against random-matrix or permuted data, not by eye.
- **Betweenness normalization** differs by library (endpoints, ordered pairs, denominator). Detect: run the toy below in both.
- **Label leakage.** Network neighbors are not independent samples. Detect: hold out whole modules and compare with random splits.
- **Relaxation score** s(i) = (1/Z) sum of w_ij s(j) leaves Z open. Pin Z, clamping of known labels and the stop rule to the reference.

## Verify on a toy case

Nodes A-E, edges AB, AC, BC, BD, BE.

- Degrees 2, 4, 2, 1, 1. The book's example vector (1, 4, 3, 1, 1) does not match its own matrix.
- B lies on 5 of the 6 pairs among the other nodes. Normalized betweenness 0.833, all others 0.
- Closeness: A 1/6, B 1/4, D 1/7.
- Top eigenvalue 2.343. Eigenvector scaled to max 1: (0.745, 1, 0.745, 0.427, 0.427).

Two 4-cliques joined by one edge between nodes 4 and 5:

- Laplacian eigenvalues 0, 3-sqrt(7) = 0.354, five times 4, 3+sqrt(7) = 5.646.
- The second eigenvector splits {1-4} from {5-8}. s'Ls/4 = 1 cut edge.

Two nodes, one edge, beta = 0.5: K has diagonal (1+e^-1)/2 = 0.684 and off-diagonal 0.316.

diag(3,2,1) truncated to rank 1: spectral error 2, Frobenius error sqrt(5) = 2.236.

Regulators {A,B,C} and {B,C,D}: similarity 0.5. Define what two empty sets give.

## Source

Book ch. 20: adjacency and centrality pp. 303-305, SVD and random matrices pp. 307-308, sparse PCA pp. 309-311, guilt by association pp. 313-314, communities pp. 314-316, Laplacian and spectral pp. 316-320, diffusion pp. 321-322. Book ch. 21: similarity and function prediction pp. 336-337, degree distribution and hierarchy pp. 338-339, motifs p. 339, 10-node example pp. 344-345. Lecture 13 slides "Scale free degree distributions", "Structural network motifs", "Relaxation labeling".
