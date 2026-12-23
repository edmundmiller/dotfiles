---
name: compbio-expression-clustering
description: Reviews, builds and debugs clustering and classification of expression or other feature matrices. Use when choosing a distance, linkage or K, porting k-means, EM or hierarchical code, chasing cluster mismatches between tools, reading gene-cluster enrichment or co-expression claims, or judging naive Bayes or SVM accuracy.
---

# Expression clustering and classification

This lens settles what "similar" means for a matrix, which model the grouping or classifier assumes, and what evidence would show the result is more than an artifact of the method.

## Write down the model first

Name these before writing or judging code. A blank is a finding.

- **Matrix.** Rows, columns, m genes by n experiments, and which axis you group. Both axes is biclustering.
- **Values.** Raw signal, log(test/reference), or per-gene standardized. Say where each scaling parameter comes from.
- **Labels.** None means clustering. Known labels for some points means classification. Do not cluster to answer a question that has labels.
- **Distance or generative model.** Hard k-means is K Gaussians with equal, spherical, fixed variance and equal priors, fit by assigning each point to one center. Relaxing any of those is a different algorithm.
- **Objective.** For k-means, the sum of squared distances to the assigned centers. For a classifier, P(X|class), P(class) and the cost of each error type.

See [generative model first](../compbio-principle-generative-model-first/SKILL.md).

## Route by question

- Do the distance, scaling, algorithm and linkage match what "similar" should mean here? [Similarity and algorithm choice](references/similarity-and-algorithm.md)
- Does this implementation compute what it claims, or why do two tools disagree? [Implementation parity](references/implementation-parity.md)
- Is K justified, are the clusters real, and does an enrichment or function claim hold? [Cluster validity](references/cluster-validity.md)
- Can we trust a classifier's score, probability or accuracy? [Classifier evaluation](references/classifier-evaluation.md)

Read the one that could change the answer. Use a second only for a separate open question.

## Non-negotiable checks

- **Scaling is deliberate.** Compare two profiles with the same shape and different magnitude. Pass when their distance is what the question requires.
- **More than one start.** Run k-means or EM from several initializations. Pass when you report the best objective and how often the runs agree.
- **Partitions compared without label ids.** Compare which pairs of points share a cluster. Pass when a relabeled partition scores as identical.
- **K is not chosen by fit alone.** Cost falls as K rises, down to 0 when K equals the number of points. Pass when a penalty, subsample stability or outside annotation supports K.
- **Enrichment states its universe.** Report N, p, k, r and the number of tests. Pass when N is the set the cluster could have drawn from and the tail includes r.
- **Test data never shaped the model.** Feature selection, scaling and tuning use training data only. Pass when the held-out samples enter after every choice is fixed.
- **Probabilities stay finite.** Compute products in log space. Pass when a far outlier gives a finite posterior, not NaN.

Sibling lenses: [null model](../compbio-principle-null-model/SKILL.md) for enrichment backgrounds, [HMM](../compbio-hmm/SKILL.md) for Viterbi against Baum-Welch training, [motif discovery](../compbio-motif-discovery/SKILL.md) for promoters of co-clustered genes, [regulatory networks](../compbio-regulatory-networks/SKILL.md) for co-expression as regulation evidence.

## Sources

MIT 6.047/6.878. Fall 2010 decks `Lecture10A_GeneExpression_Clustering` and `Lecture10B_GeneExpression_Classification`, and `Lecture10_scribeNotes`. Fall 2015 compiled notes, chapter 15 (pp. 227-240) and chapter 16 (pp. 241-252), by the page numbers printed in the page footers. Items marked "(beyond course)" come from current practice, not these sources.
