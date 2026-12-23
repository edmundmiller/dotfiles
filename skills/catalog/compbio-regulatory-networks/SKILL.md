---
name: compbio-regulatory-networks
description: Reviews epigenomics and gene-network analyses. Use when building, porting or debugging ChIP-seq QC or peak calls, IDR, ChromHMM-style chromatin states, network inference (ARACNE, Bayesian nets), centrality, spectral clustering, guilt-by-association or Hi-C matrices.
---

# Regulatory networks and epigenomics

This lens settles what a signal, state or edge is allowed to mean. It pins down the background, the statistic and the graph definition before you trust or port a result.

## Write down the model first

Name these before coding or judging.

- Data unit: read, 5' end, extended fragment, fixed bin, peak, gene or contact pair. State strand and coordinate convention.
- Background: what counts would look like with no effect (input DNA, local or genome-wide Poisson rate, distance-matched contacts, randomized network).
- Hidden variable, if any: chromatin state per bin, real vs spurious peak, module per gene, bias factor per locus.
- Edge meaning, for graphs: physical binding, correlation or conditional dependence. Directed or not, signed or not, weighted or not. Self-edges and missing data policy.

See [generative model first](../compbio-principle-generative-model-first/SKILL.md) and [null model](../compbio-principle-null-model/SKILL.md).

## Route by question

- Is this enrichment real? QC, peak calls, thresholds, replicates, a mapping or bisulfite step. [Peaks and replicates](references/peaks-and-replicates.md)
- What do the states of a genome segmentation mean, how many are there, and do two runs agree? [Chromatin states](references/chromatin-states.md)
- What does an edge mean, and can the inference method produce it from this data? [Network inference](references/network-inference.md)
- Does a hub, module, centrality, decomposition or propagated label hold up, and does my port compute the same quantity? [Network analysis](references/network-analysis.md)
- Is a 3D contact or lamina signal biology or assay bias? [Chromatin contacts](references/chromatin-contacts.md)

HMM recurrences belong to [compbio-hmm](../compbio-hmm/SKILL.md), TF motifs to [compbio-motif-discovery](../compbio-motif-discovery/SKILL.md), and expression clustering to [compbio-expression-clustering](../compbio-expression-clustering/SKILL.md).

## Non-negotiable checks

- Background matches the signal. Passes when the control went through the same filtering, extension and binning, and you can print the expected count for one bin by hand.
- Tail direction is explicit. Passes when a test at the boundary count shows whether the code computes P(X >= x) or P(X > x).
- Significance covers the number of tests. Passes when the report names an eFDR, FDR or IDR level and how it was estimated, not a bare p-value.
- Arbitrary labels and signs are aligned before diffing. Passes when states, clusters and eigenvectors are matched by content, and degenerate eigenspaces are compared as subspaces.
- Graph definition is fixed. Passes when a 5-node example gives the same degree, centrality and Laplacian in your code and the reference.
- Edges are not read as causal. Passes when each edge class names its evidence (binding, motif, expression, perturbation) and is scored against held-out data and a random network.

## Sources

2010 lecture 13 (slides `Lecture13_RegNets2c`, scribe `lecture13`) and lecture 14 (slides `Lecture14_Epigenomics`, scribe `lecture14_scribe_notes`). Book (6.047 Fall 2015 notes) ch. 19 pp. 273-298, ch. 20 pp. 299-328, ch. 21 pp. 329-346, ch. 22 pp. 347-362.
