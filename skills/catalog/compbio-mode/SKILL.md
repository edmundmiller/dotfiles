---
name: compbio-mode
description: Routes computational biology work through the compbio lenses distilled from MIT 6.047/6.878 (genomes, networks, evolution). Use for /compbio-mode or when explicitly asked to apply the compbio skills to porting, reviewing, choosing or debugging a bioinformatics method.
disable-model-invocation: true
---

# Compbio mode

This mode adds method discipline. It grants no extra permissions and keeps the current task's scope, delegation and delivery rules.

## Every task

1. Name the data shape and the model before code or judgment: what is observed, what is hidden, which score compares which two models. Read [generative-model-first](../compbio-principle-generative-model-first/SKILL.md).
2. Load the method lens that owns the question (table below). Load a second one only for a separate question.
3. Load a principle when its trigger appears.
4. Verify on the lens's toy case, or a smaller one of your own, before running on real data. Report the numbers.

## Method lenses

| Question is about                                                                                                                                   | Lens                                                                           |
| --------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------ |
| Pairwise alignment, scoring matrices, gaps, BLAST-style seeding, string matching                                                                    | [compbio-alignment](../compbio-alignment/SKILL.md)                             |
| Conservation, dN/dS, constrained elements, assembly, whole-genome alignment, duplication                                                            | [compbio-evolutionary-signatures](../compbio-evolutionary-signatures/SKILL.md) |
| Segmentation, Viterbi vs posterior, Baum-Welch, gene finding, semi-Markov, CRFs                                                                     | [compbio-hmm](../compbio-hmm/SKILL.md)                                         |
| RNA secondary structure, folding DPs, ncRNA and lincRNA evidence                                                                                    | [compbio-rna-structure](../compbio-rna-structure/SKILL.md)                     |
| Expression clustering, EM, enrichment of clusters, classifiers                                                                                      | [compbio-expression-clustering](../compbio-expression-clustering/SKILL.md)     |
| TF motifs, PWMs, EM vs Gibbs, motif scoring and enrichment, miRNA targets                                                                           | [compbio-motif-discovery](../compbio-motif-discovery/SKILL.md)                 |
| Peak calling (ChIP, GRO/PRO-seq, nascent transcription) against a background, replicates and IDR; chromatin states; network inference and structure | [compbio-regulatory-networks](../compbio-regulatory-networks/SKILL.md)         |
| Tree building, evolutionary models, gene/species tree reconciliation, coalescent                                                                    | [compbio-phylogenetics](../compbio-phylogenetics/SKILL.md)                     |
| Association mapping, LD, selection scans, population structure and history                                                                          | [compbio-population-genetics](../compbio-population-genetics/SKILL.md)         |
| Flux balance, metabolic models, microbial and metagenomic analysis                                                                                  | [compbio-metabolic-modeling](../compbio-metabolic-modeling/SKILL.md)           |

## Principles

| Trigger                                                                         | Principle                                                                      |
| ------------------------------------------------------------------------------- | ------------------------------------------------------------------------------ |
| A score, matrix, weight or threshold appears                                    | [log-odds-scores](../compbio-principle-log-odds-scores/SKILL.md)               |
| Writing, porting or diffing a dynamic program                                   | [dp-is-a-graph](../compbio-principle-dp-is-a-graph/SKILL.md)                   |
| Choosing or reviewing a method that labels, segments, clusters or finds signals | [generative-model-first](../compbio-principle-generative-model-first/SKILL.md) |
| A claim of enrichment, conservation, association or significance                | [null-model](../compbio-principle-null-model/SKILL.md)                         |

## Playbooks

**Port or reimplement a tool.** Pin the reference version. From its source, write down the model, the score (base, background, pseudocounts), the DP borders and tie-breaks, and the RNG and iteration order for stochastic steps. Build parity fixtures from the reference before writing code. Diff outputs on the lens toy cases first, then on real fixtures. When outputs diverge, bisect by stage and compare intermediate matrices, not just final output.

**Review an analysis or claim.** Name the null, the universe and the number of tests. Check the bias the null ignores (GC, length, mappability, structure). Then ask whether the method's model assumptions hold for this data. For broader design questions, use the `reviewing-research` skill.

**Choose a method or parameter.** Map each parameter to a property of the data through the generative model. If two choices remain and the difference is observable, run both on a small labeled or simulated case and let the result decide.

**Debug a mismatch.** Check in this order: indexing and coordinates (0/1-based, half-open, strand), DP borders, log base and underflow, background model, tie-breaking, then randomness.

## Reply

Lead with the answer. Don't list the lenses or principles you used. Report verified toy-case numbers and what you couldn't verify.

## Sources

MIT 6.047/6.878 Fall 2010 public lectures (compbio.mit.edu/lectures.html), slides and scribe notes via the Internet Archive. MIT OCW 6.047 Fall 2015 compiled notes (MIT6_047F15_Compiled.pdf).
