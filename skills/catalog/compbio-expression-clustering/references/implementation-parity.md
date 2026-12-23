# Implementation parity

## When this matters

- Porting or rewriting k-means, fuzzy k-means, mixture EM or hierarchical clustering.
- Two tools, versions or seeds give different clusters on the same matrix.
- Reviewing clustering code for correctness.

## Rules to pin down

Read each from the reference implementation before writing the port. Parity is defined by these choices.

| Choice              | Pin                                                                   | Reason                                                                 |
| ------------------- | --------------------------------------------------------------------- | ---------------------------------------------------------------------- |
| Distance            | Squared or unsquared, and any scaling applied inside                  | Same argmin for hard labels, different memberships and linkage heights |
| Initialization      | Method, seed, number of restarts, which run is kept                   | Lloyd iterations stop at a local optimum                               |
| Assignment tie      | Which center wins                                                     | Tied points change labels and later centroids                          |
| Empty cluster       | Error, reseed or drop                                                 | The mean of no points is undefined                                     |
| Stop rule           | Labels unchanged, center shift, objective change or iteration cap     | A cap or tolerance stops at a different state                          |
| Soft memberships    | Gaussian posterior, or an inverse-distance formula and its exponent b | They are different numbers, not two spellings                          |
| Centroid update     | Weights u^b over all points                                           | Summing over assigned members only turns it back into hard k-means     |
| Variance and priors | Fixed or fit, spherical or full                                       | Each is a different model                                              |
| Linkage             | Definition, tie order, exact or approximate pair search               | Ties and shortcuts change the tree                                     |

Hard assignment then recentering is the Viterbi training analogue. Posterior weighting then recentering is EM, the Baum-Welch analogue.

## Procedure

1. Feed both implementations the same initial centers. Compare labels and centers after each iteration, not only at the end.
2. Compare partitions by pair co-membership or adjusted Rand index (beyond course). Cluster ids are arbitrary.
3. Compare trees by the leaf set and height of each merge. Leaf order is not part of the result.
4. Then test seeding on its own. Matching seeds across random number generators usually does not give matching draws (beyond course).

## Pitfalls

- **Objective goes up.** Lloyd steps must not raise the k-means cost, and EM must not lower the likelihood. Log it each iteration. A violation is a bug.
- **Convergence read as optimality.** The 2015 notes say EM is guaranteed to find the best answer, then describe local maxima. Trust the second statement. Detect with restarts.
- **Wrong fuzzy exponent.** The form u_ik = 1 / Σ_j (d_ik/d_jk)^(2/(b-1)) needs d to be a distance. The notes also use d for squared distance. With squared distance the exponent is 1/(b-1).
- **Point on a center.** Inverse-distance memberships divide by zero. Test a point equal to a center.
- **Density underflow.** exp(-distance²/2) becomes 0 for every component, and the posterior is 0/0. Subtract the largest log term before exponentiating.
- **Approximate nearest pair.** Box or block shortcuts can miss the closest pair. Diff against an exact run on a small input.

## Verify on a toy case

**Local optimum.** Points (0,0), (0,1), (4,0), (4,1) with K = 2.

| Initial centers | Final clusters | Cost |
| --------------- | -------------- | ---- |
| (2,0), (2,1)    | split by y     | 16   |
| (0,0), (4,0)    | split by x     | 1    |

Both runs are converged. Only the second is optimal.

**Tie.** Points 0, 1, 2 with centers 0 and 2. Point 1 is tied. Giving it to the first center yields {0,1}, {2}. Giving it to the second yields {0}, {1,2}. Both cost 0.5.

**Empty cluster.** Points 0, 1, 2 with centers 0 and 100. The second cluster gets no points in the first assignment. The port must do what the reference does here, and must not carry a NaN center forward.

**Soft membership** of x = 1 to the center at 0, with the other center at 4:

| Method                                             | Membership |
| -------------------------------------------------- | ---------- |
| Hard k-means                                       | 1          |
| Inverse distance                                   | 0.75       |
| Fuzzy formula, unsquared distance, b = 2           | 0.9        |
| Squared distance with the 2/(b-1) exponent (wrong) | 0.9878     |
| Gaussian posterior, variance 1, equal priors       | 0.9820     |

**Centroid weights.** Points 1 and 3, centers 0 and 4, b = 2, unsquared distance. Memberships to the first center are 0.9 and 0.1. The new first center is 1.0244 with weights u^2 and 1.2 with weights u.

**Underflow.** x = 100, unit-variance centers at 0 and 1. Both raw densities are 0.0 in double precision. In log space the second component's posterior is 1.0 to double precision, with a log-density gap of 99.5.

## Source

- k-means steps, cost and local optima: 10A slides "More Formally" and "Cost Criterion"; book ch. 15 pp. 233-234.
- Fuzzy memberships, weighted centroid with u^b, the role of b: book pp. 234-235; scribe notes section 4.2.
- Unit-variance Gaussian model, EM, Viterbi and Baum-Welch analogy, likelihood increases each iteration: 10A slides "Expectation Maximization"; book pp. 235-237.
- Linkage and the bounding-box pair search: book pp. 237-238.
- Related training choices: [HMM lens](../../compbio-hmm/SKILL.md).
