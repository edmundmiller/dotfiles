# Network inference

## When this matters

- Choosing a method to build a regulatory network from expression, ChIP and motifs.
- Reviewing a claim that a regulator controls a target.
- Porting ARACNE, MRNET, module networks or a regression-based predictor.

## Pick the edge meaning first

| Edge type     | Means                                      | Direction                                     |
| ------------- | ------------------------------------------ | --------------------------------------------- |
| Physical      | binding or interaction, from ChIP or motif | TF to target                                  |
| Relevance     | similarity or correlation of profiles      | none                                          |
| Probabilistic | conditional dependence in a joint model    | directed (Bayesian net) or not (Markov field) |

## Rules

| Situation                                      | Choice                                                                         | Reason                                                                      |
| ---------------------------------------------- | ------------------------------------------------------------------------------ | --------------------------------------------------------------------------- |
| On/off logic, few genes                        | Boolean network                                                                | discretizes levels and encodes gates                                        |
| Time-resolved kinetics, few genes              | Differential equations                                                         | parameters are hard to estimate, especially away from equilibrium           |
| Noisy data, acyclic structure                  | Bayesian network                                                               | the joint factors into one conditional per node, scored independently       |
| Feedback loops and time series                 | Dynamic Bayesian network                                                       | cycles unroll across time points                                            |
| Higher-order undirected interactions           | Markov random field or factor graph                                            | needs a partition function, so learning is harder                           |
| Structure unknown                              | Greedy score-based search from several starts, optional structure prior        | the space of graphs cannot be enumerated                                    |
| Many indirect links from pairwise scores       | ARACNE: in each triplet drop the weakest MI edge                               | an indirect edge carries the least information                              |
| Redundant regulators                           | MRNET: maximize relevance to target, minimize redundancy among regulators      | two copies of one signal are not two regulators                             |
| Co-expressed targets, too few samples per gene | Module network: one regulatory program per gene set, reassign genes and repeat | pools data and cuts edges. Each gene gets only one module                   |
| Genome scale                                   | Cluster, infer per cluster, then revisit cross edges                           | full search is too slow                                                     |
| Predict target level from regulators           | Conditional Gaussian (linear regression), or regression tree                   | trees capture non-additive and multimodal rules                             |
| Correlated regulators, want few                | Elastic net over lasso                                                         | lasso keeps one of a correlated group and at most N variables for N samples |
| Known edges available                          | Supervised edge classifier                                                     | uses labels the unsupervised methods ignore                                 |
| Several data types                             | Integrate motif, binding, chromatin and expression                             | each alone misses or invents edges                                          |

## Pitfalls

- **Correlation read as direct regulation.** A chain or shared parent gives dependence between non-adjacent genes. Detect: condition on the third gene, or check for binding or motif support.
- **ARACNE deletes real feed-forward edges.** It removes one edge from every triangle it tests, and feed-forward loops are common regulatory motifs. Detect: list removed edges that have binding evidence. Any tolerance parameter must match the reference.
- **Cycles forced into a DAG.** A static Bayesian net cannot hold feedback. Detect: compare with time-series or known autoregulation.
- **Direction from observational data.** Structures with the same conditional independences score equally (beyond course). Detect: see whether reversing an edge changes the score. Use perturbations or TF identity.
- **Coexpression assumed to mean co-regulation.** Coexpressed genes may not share regulators. Detect: test shared motif or binding within the module.
- **Variance estimator.** The maximum likelihood sigma^2 divides by n, not n-p. Detect: the regression toy below.
- **Local optimum.** Greedy search misses interactions. Detect: edge stability across restarts and bootstraps.
- **No baseline.** Held-out prediction means little alone. Compare with a random network of the same size, as the fly example in the lecture did.
- **Evaluation leakage.** Selecting regulators on all samples and then holding some out inflates accuracy (beyond course). Detect: rerun selection inside each fold.

## Verify on a toy case

Chain X1 -> X2 -> X3. X1 is a fair bit, each step flips with probability 0.1.

- I(X1;X2) = I(X2;X3) = 1 - H(0.1) = 0.531 bits.
- X1 to X3 flips with probability 0.18, so I(X1;X3) = 0.320 bits.
- ARACNE removes X1-X3 and keeps the chain.
- Add a real X1 -> X3 edge: X3 copies X2 with probability 0.8 or X1 with 0.2, then flips with 0.1. MI is 0.531 for X1-X2, 0.482 for X2-X3, 0.356 for X1-X3. ARACNE still removes the real X1-X3 edge.

Regression x = (0,1,2,3), y = (1,3,4,8): weight 2.2, intercept 0.7, residual sum of squares 1.8. ML sigma^2 = 0.45. Dividing by n-2 gives 0.90.

## Source

Lecture 13 slides "Mathematical representations", "Examples of PGMs", "Structure learning", "Information-theoretic approaches", "Learning regulatory programs of modules", "Divide and conquer", "Modeling the regulatory functions". Book ch. 20: network types p. 302, lasso and elastic net pp. 310-312. Book ch. 21: representations and PGMs pp. 332-333, parameter and structure learning pp. 333-334, indirect links p. 334, modules p. 335, expression prediction pp. 335-336. Motifs p. 339.
