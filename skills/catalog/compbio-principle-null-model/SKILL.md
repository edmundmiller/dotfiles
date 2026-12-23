---
name: compbio-principle-null-model
description: "Apply when a genomics result claims enrichment, conservation, association or significance: name the null model, count the tests, and check that the null matches the data's biases before trusting a p-value."
disable-model-invocation: true
---

# State the null model and count the tests

A p-value is only as good as its null model. In genomics, most false discoveries come from a null that ignores a bias the data has: GC content, gene length, mappability, repeats, population structure, ascertainment. The rest come from not counting the tests.

For any significance claim:

- **Name the null.** Write what "random" means: shuffled sequence that keeps dinucleotide composition, genes drawn from the same background universe, ancestral repeats as neutral sites, permuted labels. A uniform or i.i.d. null on structured sequence makes everything significant.
- **Match the universe.** For enrichment (hypergeometric or Fisher), the background set is the genes that could have been selected: expressed, assayed, on the array. Using the whole genome inflates enrichment.
- **Count the tests.** Every motif, k-mer, window, SNP or gene set tested counts. Use Bonferroni to control the family-wise error rate (genome-wide SNP threshold 5e-8). Use Benjamini-Hochberg to control the false discovery rate for screens. Report which one.
- **Look at the whole distribution.** A Q-Q plot of p-values shows inflation from structure or a broken null before you read the top hits.
- **Calibrate empirically when the null is unclear.** Run the full pipeline on shuffled or permuted input. Whatever it finds there is the noise floor.

## Verify on a toy case

Hypergeometric enrichment. N = 100 genes, 10 annotated. A cluster of 8 genes contains 4 annotated. Expected count is 0.8. P(X ≥ 4) = 0.00305.

Ten p-values: 0.001, 0.008, 0.039, 0.041, 0.042, 0.06, 0.074, 0.205, 0.212, 0.216. At α = 0.05, Bonferroni keeps 1 (0.001). Benjamini-Hochberg keeps 2 (0.001, 0.008). A pipeline that reports 5 "significant" hits here didn't correct.

## Related

- Score models behind the statistic: [compbio-principle-log-odds-scores](../compbio-principle-log-odds-scores/SKILL.md)
- Enrichment of clusters: [compbio-expression-clustering](../compbio-expression-clustering/SKILL.md)
- GWAS thresholds and structure: [compbio-population-genetics](../compbio-population-genetics/SKILL.md)
- Choosing a neutral background for conservation: [compbio-evolutionary-signatures](../compbio-evolutionary-signatures/SKILL.md)
- The broader research-design review: `reviewing-research` skill

## Sources

Lecture 10A/10B (hypergeometric cluster enrichment). Lecture 17 (Daly, genome-wide significance). Book ch. 4 (ancestral repeats as neutral background). Ch. 13, p. 223 (Bonferroni over ~150M bases). Ch. 15, p. 238 (hypergeometric). Ch. 31, pp. 487-488 (5e-8, Manhattan and Q-Q plots). Ch. 36, p. 523 (wrong background model in cancer mutation calls).
