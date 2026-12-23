# Microbial abundance

## When this matters

Reviewing a 16S or metagenomic pipeline, a taxon co-occurrence network, a disease or environment classifier, a population dynamics model, or a horizontal gene transfer call.

## Rules

| Situation                         | Choice                                                                                      | Reason                                                                                                        |
| --------------------------------- | ------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------- |
| Correlating taxa                  | Variance of `log(f_i / f_j)`, or a sparse compositional method (e.g. SparCC, beyond course) | The sample total cancels in the ratio. Pearson on fractions creates correlations.                             |
| Zero counts (beyond course)       | State the pseudocount or zero model and vary it                                             | Log ratios are undefined at 0.                                                                                |
| Few dominant taxa                 | Distrust Pearson most                                                                       | A low effective number of species makes closure artifacts large.                                              |
| Sparse inference                  | State the assumption: many taxa, few true correlations                                      | The log-ratio variances only determine covariances under it.                                                  |
| Categories already known          | Supervised learning (random forest, SVM)                                                    | PCA and clustering give the same groups whatever you ask and cannot use outside labels.                       |
| Categories unknown, mixed sources | Topic model                                                                                 | It treats a sample as a mixture of subpopulations.                                                            |
| No single marker separates groups | Classify on the whole abundance vector                                                      | In the IBD study only one taxon was significant alone, the forest reached about 90% cross-validated accuracy. |
| Diagnostic claim                  | Accuracy on held-out subjects against the majority-class rate (beyond course)               | Inter-patient variation is large.                                                                             |
| Diversity comparison              | Fix or model sampling depth                                                                 | Depth changes what is observed.                                                                               |
| Predictive taxon                  | Call it a predictor, not a cause                                                            | Healthy people carried the bacterial vaginosis signature, so other factors matter.                            |
| Recent horizontal transfer        | Identical genes in distant lineages (the studies used about 3% 16S distance)                | Vertical descent does not keep sequences identical at that distance.                                          |
| Explaining transfer rates         | Test ecology before phylogeny and geography                                                 | Shared body site predicted exchange, continent barely did.                                                    |
| Time series with interactions     | ODE on abundances                                                                           | Check first that gene exchange does not change what a "species" does over the window.                         |

## Pitfalls

- **Closure artifacts.** Detect: permute each taxon independently across samples, renormalize, and recompute. Correlations that survive come from the normalization.
- **Low log-ratio variance read as interaction.** Zero variance means the two stay proportional. Two constant taxa also score 0.
- **Contaminants as signal.** A topic model's strongest split in one person traced to chloroplast sequence. Detect: check the top features of each component for organelle, host and reagent taxa.
- **Tiny cohorts with many time points.** A year of daily samples from two subjects is still two subjects. Detect: count independent subjects, not rows.
- **Perturbation versus new state.** One donor's community returned after travel, the other's did not after Salmonella. Do not assume recovery when pooling before and after.
- **Leakage across folds** (beyond course). Repeated samples of one subject in train and test inflate accuracy. Group folds by subject.

## Verify on a toy case

Absolute counts in 4 samples: A is `10, 20, 40, 80`, B and C are `10, 10, 10, 10`. Nothing links B to C or A.

- Fractions of A are `1/3, 1/2, 2/3, 4/5`.
- Pearson on fractions: `r(B, C) = +1`, `r(A, B) = -1`. Both are artifacts.
- `var(ln(f_B / f_C)) = 0` and `var(ln(f_A / f_B)) = 0.601` (population variance, 0.801 sample variance). The second equals the variance of `ln` of the absolute A counts, because B is constant.
- Shuffle the order of A: `r(B, C)` stays `+1`.

Effective number of species, `exp(H)` with natural log (beyond course): 4 equal taxa give 4.0. Fractions `0.97, 0.01, 0.01, 0.01` give `H = 0.168` and 1.18.

## Related

- [Expression and clustering](../../compbio-expression-clustering/SKILL.md) for supervised versus unsupervised method choice.
- [Phylogenetics](../../compbio-phylogenetics/SKILL.md) for gene tree and species tree reconciliation of duplication, loss and transfer.

## Source

`lecture22` notes: survey to ODE steps, PCA limits, supervised learning, IBD, topic models, vaginosis, compositional effects and log ratios, time series and transfer. Book chapter 6: OTU workflow p114, IBD p115 to 116, two-donor study p116 to 119, transfer p121 to 122.
