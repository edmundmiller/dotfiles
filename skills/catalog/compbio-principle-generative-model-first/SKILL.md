---
name: compbio-principle-generative-model-first
description: "Apply when designing, choosing or reviewing a method that labels, segments, clusters or finds signals in biological data: write the process that would generate the data before picking an algorithm."
disable-model-invocation: true
---

# Write the generative model first

Write down how the data would be generated under your hypothesis: hidden variables, what each emits, and the parameters. The inference algorithm follows from that. An HMM is the generative story for segmentation. A mixture model is the one for clustering. A PWM plus background is the one for motifs. Choosing "use k-means" or "use an HMM" before writing the story gets the assumptions by accident.

From the written model, read off:

- **What's hidden and what's observed.** Hidden labels mean EM or sampling for learning, and Viterbi or posterior decoding for labels.
- **The assumptions you're paying for.** An HMM state's length is geometric. K-means assumes spherical clusters of equal variance. A PWM assumes independent positions. If the biology violates an assumption that matters (exon lengths, correlated sites), change the model: semi-Markov, a Gaussian mixture, dinucleotide terms.
- **Generative or discriminative.** Generative (HMM, naive Bayes) models P(x, y) and can simulate data and fill in missing pieces. Discriminative (CRF, SVM) models P(y | x) only. It uses overlapping features freely but can't generate. Pick discriminative when you have labels and rich correlated evidence. Pick generative when labels are scarce or you need to simulate.
- **A simulation test.** Sample data from the model with known parameters and check that your implementation recovers them. This is the cheapest correctness test for EM, HMM and clustering code.

The sign you skipped this is a parameter (a k, a pseudocount, a transition probability) that nobody can map to a property of the data.

## Verify on a toy case

GC-rich model emits G and C at 0.4 each, A and T at 0.1. Background is uniform 0.25. For GGCGAT the log-likelihood ratio is 4·log2(0.4/0.25) + 2·log2(0.1/0.25) = 2.712 - 2.644 = 0.068 bits. The two AT bases almost cancel four GC bases, which a "count the GCs" heuristic hides.

## Related

- [compbio-hmm](../compbio-hmm/SKILL.md), [compbio-expression-clustering](../compbio-expression-clustering/SKILL.md), [compbio-motif-discovery](../compbio-motif-discovery/SKILL.md)
- Scores from these models: [compbio-principle-log-odds-scores](../compbio-principle-log-odds-scores/SKILL.md)

## Sources

Lecture 6 (2010 slides "HMMs I", generation before evaluation and parsing). Lecture 10A/10B (k-means as a generative model, naive Bayes vs SVM). Book ch. 7, pp. 130 and 137. Ch. 9, p. 170 (HMM vs CRF). Ch. 15, p. 235. Ch. 16, pp. 241 and 247.
