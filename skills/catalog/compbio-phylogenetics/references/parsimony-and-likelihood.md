# Parsimony and likelihood

## When this matters

Choosing how to score a tree from aligned characters, implementing or porting a scorer, or debugging ancestral states, scores or log-likelihoods that differ from a reference tool.

## Rules

| Situation                                                                             | Choice                                         | Reason                                                                            |
| ------------------------------------------------------------------------------------- | ---------------------------------------------- | --------------------------------------------------------------------------------- |
| Short branches, little repeated change, need a fast score                             | Parsimony                                      | It counts the fewest substitutions                                                |
| Unequal or long branches, much homoplasy                                              | Likelihood                                     | Parsimony has no branch lengths, so it cannot expect more change on long branches |
| Unit costs, binary tree                                                               | Fitch sets                                     | Intersection if nonempty, else union and add 1                                    |
| Unequal costs (for example transversions cost more)                                   | Dynamic programming over node states (Sankoff) | Fitch sets only count unit changes                                                |
| Comparing topologies statistically, or need branch lengths or ancestral probabilities | Maximum likelihood by peeling                  | Sums over all internal states under an explicit model                             |
| Have a defensible prior on trees and want posterior probabilities                     | Maximum a posteriori or MCMC                   | Adds `P(T, B)`, for example Yule or birth-death                                   |
| Model assumptions clearly violated                                                    | Change the model before the search             | A wrong model can give a wrong tree with any amount of search                     |

Likelihood can also be misled by heavy homoplasy. It costs `O(n m k^2)` per tree for n leaves, m sites and k states. The recurrence is in [SKILL.md](../SKILL.md).

The same leaves-to-root table serves parsimony (min of sums) and likelihood (sum of products). See [compbio-principle-dp-is-a-graph](../../compbio-principle-dp-is-a-graph/SKILL.md).

## Pitfalls

- Sum or max. Peeling sums over internal states. The book also speaks of using the "maximum likelihood assignment" of internal sequences, which contradicts its own formula. A max gives the best single history, not `P(D | T, B)`. Detect with the `4^n` sum in toy 2.
- Sankoff leaf initialization. The observed state costs 0 and every other state costs infinity. A cost of 1 for other states happens to work with unit costs and fails with weighted costs. Detect with toy 3.
- Fitch traceback does not enumerate every optimal labeling. Two correct tools can report the same score and different ancestral states. Compare scores first, then each tool's tie rule.
- Fitch as written assumes a binary tree. Polytomies need a different rule (beyond course).
- Index order. Peeling needs post-order, children before parents. The slides number the root `2n - 1`, but the book's parsimony section numbers from the root. The book's leaf range "N-1 through 2N-1" is off by one.
- Root prior. Multiply by base frequencies once, at the root. A missing factor changes every site by a constant under Jukes-Cantor (0.25), so topology ranks look right while the log-likelihood is wrong by `m ln 4`.
- Underflow. In float64, `0.25^538` is 0. Accumulate sites as a sum of logs, and rescale the node vectors on large trees (scaling is beyond course).
- Gaps and ambiguity codes. Tools differ: missing data (leaf vector of 1 for every allowed state), a fifth state, or dropped columns (beyond course). Match the reference before comparing numbers.
- Site independence fails for paired RNA positions. See [compbio-rna-structure](../../compbio-rna-structure/SKILL.md).
- Root position. Jukes-Cantor is reversible, so moving the root along a branch must not change the likelihood (beyond course). Use this as a test, and do not read a root from such a likelihood.

## Verify on a toy case

**1. Parsimony.** Tree `(((M,R),H),D)` with M = A, R = G, H = A, D = G. Name the internal nodes B1 = (M,R), B2 = (B1,H), B3 = root.

- Fitch sets: B1 = {A,G}, B2 = {A}, B3 = {A,G}. Score 2.
- Enumerating all 64 labelings of (B1, B2, B3) gives three optimal ones: AAA, AAG and GGG.
- Fitch traceback can reach AAA and AAG only. It never produces GGG.

**2. Peeling.** Tree `((x,y),z)`. Every branch has `P(same) = 0.7` and `P(each other base) = 0.1`, which is `d = 0.3831` under Jukes-Cantor. Leaves x = A, y = G, z = A.

| Node  | A      | C      | G      | T      |
| ----- | ------ | ------ | ------ | ------ |
| (x,y) | 0.07   | 0.01   | 0.07   | 0.01   |
| root  | 0.0406 | 0.0022 | 0.0058 | 0.0022 |

- Site likelihood = 0.25 × 0.0508 = 0.0127.
- A max in place of each sum gives 0.008575.
- Over all 64 leaf patterns the correct code sums to 1.0. The max version sums to 0.5782.
- A product of 171 sites of likelihood 0.0127 underflows float64. The log sum does not.

**3. Weighted Sankoff.** Two leaves A and C under one root. Transitions cost 1, transversions cost 3. With infinity initialization the root costs for A, C, G, T are 3, 3, 4, 4 and the minimum is 3. With a leaf cost of 1 for unobserved states they are 1, 1, 2, 2 and the minimum is a wrong 1.

## Source

- Fitch scoring, traceback and dynamic programming: `Lecture15_Phylogenetics` parsimony slides, book pp. 414-415.
- Likelihood, posterior, priors, peeling, leaf initialization, advantages and limits: `Lecture15_Phylogenetics` likelihood slides, book pp. 416-419.
- Complexity and site independence: `lecture16_scribe_notes`, book p. 418.
