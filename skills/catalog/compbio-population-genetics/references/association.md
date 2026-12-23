# GWAS and eQTL association

## When this matters

Reviewing or building a case-control or quantitative-trait association, an eQTL scan, a meta-analysis, or a port of an association test. Also any "we found a significant SNP" claim.

## Order of work

1. **Sample QC.** Remove duplicates, close relatives, low call rate and sex mismatches.
2. **Variant QC.** Call rate, minor allele frequency, HWE, Mendelian errors where trios exist. Check missingness separately in cases and controls.
3. **Structure.** Principal components, structured association or genomic control, plus known covariates.
4. **Test.** Start with a single-variant chi-square or regression. Results that need an elaborate multi-marker model are often less reliable.
5. **Diagnose.** Q-Q plot, then Manhattan plot.
6. **Replicate.** Independent samples, then meta-analysis.

## Rules

| Situation                                               | Choice                                                                  | Reason                                                                         |
| ------------------------------------------------------- | ----------------------------------------------------------------------- | ------------------------------------------------------------------------------ |
| Human common-variant GWAS                               | Threshold 5e-8 (0.05 over about 1e6 independent tests)                  | Dense-map estimates range from 2.5e-8 to 7.2e-8.                               |
| Other organism, panel, or sequencing with rare variants | Derive the threshold from the number of effective tests (beyond course) | 5e-8 encodes the human common-variant count.                                   |
| Many discoveries wanted, some false ones acceptable     | FDR control (Benjamini-Hochberg is step-up)                             | Bonferroni controls any false positive and loses power.                        |
| Q-Q departs early and everywhere                        | Fix confounding before reading hits                                     | True signal departs in the tail only.                                          |
| One region with unusual LD, such as MHC                 | Plot with and without it                                                | It can dominate the Q-Q plot.                                                  |
| Ancestry differs between cases and controls             | Adjust with PCs or stratify                                             | Frequency differences become false associations.                               |
| Combining studies with different arrays                 | Impute to a common panel, keep each study as a stratum                  | Stratifying keeps case-control matching.                                       |
| Rare, highly penetrant variant, families available      | [Pedigree linkage](pedigree-linkage.md)                                 | Linkage finds rare alleles carried by a few families, often founder mutations. |
| Rare variants in candidate genes                        | Resequencing, pooled or exome                                           | Arrays tag common variation.                                                   |

## eQTL specifics

| Decision                 | Choice                                                | Reason                                                                                        |
| ------------------------ | ----------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| Model                    | Expression on dosage 0/1/2 plus covariates            | Each gene is a quantitative trait.                                                            |
| Cis window               | 1 Mb is convention. Report it                         | It is arbitrary and changes the hit count.                                                    |
| Hidden batch and biology | Add expression PCs as covariates, and report how many | There is no optimal number.                                                                   |
| Trans analysis           | Recheck the PC count, or use cross-phenotype tests    | Removing variance can remove trans signal.                                                    |
| MAF cutoff and window    | Set before looking at hit counts                      | Tuning them to maximize hits inflates results (the source describes this practice as common). |
| Microarray expression    | Drop probes that overlap common variants              | A variant under the probe changes binding, not expression.                                    |
| Interpreting a hit       | State tissue and cohort, claim correlation only       | Many eQTLs are tissue specific, and about 30-40% of study results reproduce.                  |

## Pitfalls

- **Effect allele flipped** between genotype file, imputation panel and summary statistics. Detect it by comparing allele frequency per variant with the reference. A/T and C/G variants are strand-ambiguous (beyond course).
- **Continuity correction differs.** Some libraries apply Yates to 2x2 tables by default, for example SciPy `chi2_contingency` (beyond course). Match the reference tool.
- **Alleles counted as independent samples.** An allele-count test assumes HWE. A genotype trend test or regression does not (beyond course).
- **Threshold typo.** The book prints `5*10e-8` (p. 486), which is 5e-7. Write `5e-8`.
- **Tests undercounted.** Count every phenotype, tissue, model and filter setting tried.
- **Nearest gene called causal.** Most hits are noncoding and a region can hold several genes. Require fine mapping, expression or functional evidence.
- **Network enrichment of hits** inherits study bias. Compare with permuted node labels.

## Verify on a toy case

**Allele test** (lecture 17, IL23R rs11209026). Cases A=22, G=976. Controls A=68, G=932.

- Uncorrected chi-square is 24.52, p = 7.3e-7. With Yates it is 23.47, p = 1.27e-6.
- Odds ratio for A is 0.309. For G it is 3.24, with the same p-value.
- This misses 5e-8 alone. It is a confirmed locus, so one study below threshold is not proof of absence.

**Stratification.** No effect inside either group.

| Group  | Case A, a | Control A, a | Odds ratio |
| ------ | --------- | ------------ | ---------- |
| 1      | 128, 32   | 32, 8        | 1.0        |
| 2      | 8, 32     | 32, 128      | 1.0        |
| Pooled | 136, 64   | 64, 136      | 4.52       |

Pooled chi-square is 51.84, p = 6.0e-13. A pipeline that reports this as a hit has no structure control.

**Multiple testing** (beyond course). P-values 0.001, 0.025, 0.029, 0.039, 0.6 at 0.05: Bonferroni rejects 1, Benjamini-Hochberg rejects 4. Code that stops at the first failure rejects 1 and is wrong.

**Genomic control** (beyond course). `lambda = median(chi2) / 0.4549`. Statistics 0.1, 0.3, 0.6, 1.0, 5.0 give `lambda = 1.32`.

**eQTL coding.** Dosage `0,0,1,1,2,2`, expression `10,12,8,10,6,8` gives slope -2 and intercept 11. With dosage `2-x` the slope is +2 and intercept 7.

## Source

- QC steps, sample and SNP removal counts, test choice, IL23R table, replication, imputation, meta-analysis: lecture 17 slides.
- Threshold, FDR, Manhattan and Q-Q, MHC, causal gene difficulty, network permutation: book ch. 31, pp. 485-488.
- Linkage versus association: book ch. 31, p. 488.
- eQTL model, window, MAF, PCA, probes, reproducibility: book ch. 32, pp. 496-498.
