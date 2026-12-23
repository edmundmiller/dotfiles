# Search and support

## When this matters

Setting up or reviewing a heuristic tree search or MCMC, explaining why two runs return different trees, or deciding whether a clade is real.

## Rules

| Situation                                       | Choice                                                             | Reason                                                                     |
| ----------------------------------------------- | ------------------------------------------------------------------ | -------------------------------------------------------------------------- |
| A handful of taxa                               | Score every topology                                               | Exhaustive search removes search error                                     |
| Larger sets                                     | Start from an NJ tree, then local rearrangements                   | Tree space grows too fast, and search is NP-hard                           |
| Cheap local moves                               | Nearest neighbor interchange (NNI)                                 | Swaps subtrees across one internal branch                                  |
| Stuck in a local optimum                        | Subtree prune and regraft (SPR) or tree bisection and reconnection | Larger moves. NNI is a special case of SPR                                 |
| Want one best tree                              | Hill climb from several starts (several starts is beyond course)   | One start gives no sign of other optima                                    |
| Want posterior probabilities of trees or splits | Metropolis-Hastings, discard burn-in, then sample                  | Visits states in proportion to their posterior                             |
| Want sampling support for splits                | Bootstrap columns                                                  | Resample m of m columns with replacement, rebuild, repeat about 1000 times |

Metropolis-Hastings acceptance, from current state x to proposal y:

```
alpha = min(1, [post(y) * q(x | y)] / [post(x) * q(y | x)])
```

The posterior ratio equals the likelihood ratio only with a flat prior. The `q` terms cancel only for a symmetric proposal. On rejection, record the current state again.

## Pitfalls

- Missing Hastings term. SPR and branch length proposals are often asymmetric. The chain still runs and the acceptance rate looks normal. Detect by testing the sampler on a target with known probabilities (toy 2).
- Disconnected proposals. Every tree must be reachable from every other tree.
- Step size. A very low acceptance rate means the proposals are too large. Very small steps mix slowly. Compare independent chains.
- A greedy search that accepts only improvements is an optimizer. Its visited trees are not posterior samples.
- Catalan numbers (book p. 419) count tree shapes, not labeled phylogenies. Size exhaustive search with `(2n-5)!!` unrooted or `(2n-3)!!` rooted topologies (beyond course).
- The book describes bootstrapping as running on subsets of sites. Follow the slide: same number of columns, with replacement.
- Ties. When replicates give equal scores, the tie rule changes support (toy 3). Detect by shuffling taxon order and fixing the seed, then comparing support.
- Bootstrap measures sensitivity to which columns were sampled. It does not detect a wrong model, long branch attraction or a paralog in the matrix, and these can get high support (beyond course).
- Columns are resampled as independent sites. Linked sites or concatenated genes with different histories make support look stronger than it is (beyond course).
- Port parity. Random number streams differ across languages. Compare deterministic steps on the same replicate alignments, then compare support values within Monte Carlo error.

## Verify on a toy case

**1. Tree counts.**

| Taxa | Unrooted     | Rooted       | NNI neighbors of one unrooted tree |
| ---- | ------------ | ------------ | ---------------------------------- |
| 4    | 3            | 15           | 2                                  |
| 5    | 15           | 105          | 4                                  |
| 10   | 2,027,025    | 34,459,425   | 14                                 |
| 20   | about 2.2e20 | about 8.2e21 | 34                                 |

**2. Hastings term.** Two trees with posterior 2/3 and 1/3. From tree 1, propose tree 2 with probability 0.5. From tree 2, propose tree 1 with probability 0.25. Otherwise propose staying.

- Correct: accept the move from 1 to 2 with probability 0.25. The chain spends 2/3 of its time in tree 1.
- Without the `q` terms: accept it with probability 0.5. The chain spends 1/2 of its time in tree 1.

**3. Bootstrap ties.** Four taxa, four informative columns: three favor AB|CD and one favors AC|BD. Enumerating all 256 resamples, AB|CD wins outright in 189, ties 2 to 2 in 54 and loses in 13.

| Tie rule           | Support for AB\|CD |
| ------------------ | ------------------ |
| Ties count against | 189/256 = 0.738    |
| Ties split evenly  | 0.844              |
| Ties go to AB\|CD  | 243/256 = 0.949    |

## Source

- NNI, SPR, search loop, MCMC, burn-in and thinning: `Lecture15_Phylogenetics` search slides, book pp. 419-420.
- Metropolis-Hastings ratio and flat prior assumption: `Lecture15_Phylogenetics` Metropolis-Hastings slides.
- Bootstrap procedure: `Lecture15_Phylogenetics` tree reliability slide.
