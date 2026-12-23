# Distances and distance trees

## When this matters

Choosing a distance correction, choosing UPGMA or neighbor joining (NJ), porting either one, or explaining why two tools give different trees or branch lengths from the same alignment.

## Rules

| Situation                                          | Choice                                        | Reason                                                                                    |
| -------------------------------------------------- | --------------------------------------------- | ----------------------------------------------------------------------------------------- |
| Raw mismatch fraction p used as a tree distance    | Correct it first                              | p saturates and does not add along a path, because repeated hits at one site hide changes |
| DNA, one rate, equal base frequencies              | Jukes-Cantor, `d = -3/4 ln(1 - 4p/3)`         | One parameter                                                                             |
| Transitions (A-G, C-T) outnumber transversions     | Kimura two-parameter                          | Separate rates for the two classes                                                        |
| Unequal base frequencies                           | HKY or a richer model                         | HKY adds equilibrium frequencies to Kimura                                                |
| Coding sequence, question is about selection       | Synonymous and non-synonymous rates           | See [compbio-evolutionary-signatures](../../compbio-evolutionary-signatures/SKILL.md)     |
| Distances are ultrametric (molecular clock holds)  | UPGMA is correct                              | All leaves are equally far from the root                                                  |
| Distances are additive but rates differ by lineage | NJ                                            | NJ is guaranteed correct on additive input, UPGMA is not                                  |
| Real noisy distances                               | NJ, often as the start of a likelihood search | UPGMA typically gives a poor tree                                                         |
| Need ancestral states or per-site history          | Character method                              | Distances discard the columns                                                             |

Kimura distance, with P the transition fraction and Q the transversion fraction (beyond course, the slides give only the matrix): `d = -1/2 ln(1 - 2P - Q) - 1/4 ln(1 - 2Q)`.

### NJ, exactly

L is the set of nodes still active.

1. `r_i = sum_k d_ik / (|L| - 2)`, summed over active k.
2. Join the pair that minimizes `Q_ij = d_ij - r_i - r_j`. Do not minimize raw `d_ij`.
3. Branch lengths are `d_ik = (d_ij + r_i - r_j) / 2` and `d_jk = d_ij - d_ik`.
4. New distances are `d_km = (d_im + d_jm - d_ij) / 2`.
5. Stop at two active nodes and join them with length `d_ij`.

### UPGMA, exactly

The distance between clusters is the mean over all member pairs, so a merge weights each child by its size. The new node has height `d_ij / 2`. A branch length is parent height minus child height, not `d_ij / 2`.

## Pitfalls

- Saturation. Jukes-Cantor is undefined at `p >= 0.75`, and its uncertainty is very large just below. Detect by listing the maximum pairwise p before building.
- Weighting children equally in UPGMA gives a different algorithm, WPGMA (beyond course). Detect with toy 2.
- `|L|` in the NJ divisor is the current active count. Using the starting taxon count, or every node created so far, can keep the topology and corrupt branch lengths. Detect with toy 3. The book's wording ("number of nodes in the tree") invites this.
- Ties are built into NJ. With four active nodes the two complementary pairs always score the same, and with three all pairs tie. Node names and Newick order then depend on input order. Compare unrooted splits, or copy the reference tool's tie rule for byte parity.
- NJ on non-additive data can produce negative branch lengths (beyond course). Check whether the reference tool clamps, redistributes or prints them.
- UPGMA on unequal rates joins the slow lineages and leaves the fast ones outside. Detect by comparing with NJ or by testing the four-point condition.
- The slide's Kimura matrix places `s` at the transition positions, but its formulas use `s` for the transversion probability. The extracted slide text also drops the factor 2 in `u`. The correct pair is transversion `(1 - e^(-4 beta t)) / 4` and transition `(1 + e^(-4 beta t) - 2 e^(-2(alpha+beta) t)) / 4`. Detect: both must be 0 at `t = 0`.
- Branch length units. In Jukes-Cantor, `d = 3 alpha t` expected substitutions per site, so `P(same) = 1/4 + 3/4 e^(-4d/3)`. Code that passes d where `alpha t` is expected is off by a factor of 3.

## Verify on a toy case

**1. Corrections.** `p = 0.3` gives Jukes-Cantor `d = 0.3831`. The same 30% split as `P = 0.2`, `Q = 0.1` gives Kimura `d = 0.4024`. For p = 0.1 through 0.7, Jukes-Cantor gives 0.11, 0.23, 0.38, 0.57, 0.82, 1.21, 2.03. A step matrix with 0.7 to stay and 0.1 per change, applied four times to A, gives A = 0.3472 and each other base 0.2176. The book prints 0.2196, which does not sum to 1.

**2. Linkage.** Distances: AB 2, AC 4, BC 4, AD 10, BD 10, CD 7. Both methods join AB at height 1, then C at height 2.

| Method | Distance from ABC to D | Root height |
| ------ | ---------------------- | ----------- |
| UPGMA  | (10 + 10 + 7) / 3 = 9  | 4.5         |
| WPGMA  | (10 + 7) / 2 = 8.5     | 4.25        |

**3. Additive, unequal rates.** The true tree is `((A,B),(C,D))` with leaf branches A 1, B 4, C 1, D 4 and internal branch 1. Distances: AB 5, AC 3, AD 6, BC 6, BD 9, CD 5.

- UPGMA joins A with C first (height 1.5). Wrong.
- NJ has r = 7, 10, 7, 10 for A to D. `Q_AB = Q_CD = -12` and every other pair is -11. It recovers the splits and all five branch lengths.

For the divisor bug, add a fifth leaf. Distances: AB 5, AC 4, AD 4, AE 9, BC 7, BD 7, BE 12, CD 4, CE 9, DE 7. Join A with B, then C with (AB). C's leaf branch must be exactly 2. A divisor frozen at the starting `n - 2 = 3` gives 11/6.

## Source

- Markov model, Jukes-Cantor and Kimura: `Lecture15_Phylogenetics` distance slides, book pp. 405-408.
- Ultrametric, additive, UPGMA, NJ and their guarantees: `Lecture15_Phylogenetics` tree-building slides, `lecture15_scribe_notes`, book pp. 409-412.
- HKY: `lecture16_scribe_notes`, book p. 438.
