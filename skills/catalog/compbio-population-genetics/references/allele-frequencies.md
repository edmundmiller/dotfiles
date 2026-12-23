# Allele frequencies, HWE, Fst and drift

## When this matters

Porting or reviewing code that counts alleles, filters variants by frequency or Hardy-Weinberg, compares populations, or simulates drift and selection.

## Rules

| Situation                        | Choice                                                                                                             | Reason                                                                                            |
| -------------------------------- | ------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------- |
| Allele frequency from genotypes  | `p = (2*AA + Aa) / (2*n)`, with `n` the non-missing samples                                                        | Each diploid sample holds two alleles.                                                            |
| Which allele is "derived"        | Polarize against an outgroup such as chimpanzee                                                                    | Minor, reference and derived are three different labels.                                          |
| HWE as genotype QC               | Filter on deviation, in controls or within one ancestry group                                                      | A true disease effect or mixed ancestry also breaks HWE (the control-only rule is beyond course). |
| Expected genotype count is small | Use an exact HWE test (beyond course)                                                                              | Chi-square is an approximation that fails at small counts.                                        |
| Heterozygosity                   | `1 - sum(p_i^2)`, or `2pq` for two alleles                                                                         | It works for multiallelic sites too.                                                              |
| Fst for two groups               | `(Ht - Hs) / Ht`                                                                                                   | It is the fraction of heterozygosity lost by splitting the pooled sample.                         |
| Fst across many variants         | Divide summed numerators by summed denominators, and name the estimator (Hudson or Weir-Cockerham) (beyond course) | A mean of per-variant ratios lets rare variants dominate.                                         |
| Drift only                       | Fixation probability of a new allele is `1/(2N)`, time about `4N` generations                                      | `N` diploids carry `2N` copies.                                                                   |
| Drift plus selection `s`         | Fixation probability `(1 - e^(-2s)) / (1 - e^(-4Ns))`                                                              | It replaces `1/(2N)`, which is its limit as `s` goes to 0.                                        |
| Which `N`                        | Effective size, about 10,000 for humans                                                                            | Census size does not predict diversity after bottlenecks.                                         |

## Pitfalls

- **Pooled ancestry looks like genotyping error.** Mixing groups with different `p` gives too few heterozygotes. Detect it by testing HWE within each group before dropping the variant.
- **HWE filter removes the signal.** A causal variant can deviate in cases. Check whether the filter was applied to cases.
- **Toy number quoted as a fact.** The book says human Fst "is only 0.0625" (p. 463). That value is the worked example on the lecture 18 slide, not a human estimate. Do not use it as a reference value.
- **Unweighted subpopulations.** `Hs` as a plain average and `Hs` weighted by sample size differ when group sizes differ. Test a port with unequal groups.
- **Negative Fst.** Sample-size-corrected estimators can return small negative values (beyond course). Do not clip them before averaging.
- **Monomorphic sites.** `Ht = 0` makes Fst undefined. Check that the code skips the site instead of emitting 0 or NaN into a mean.
- **Rare-allele excess read as selection.** Bottlenecks followed by exponential growth also produce it. Compare with the genome-wide frequency spectrum.

## Verify on a toy case

**Frequency and HWE.** Genotypes `AA=6, AT=4, TT=0`, `n=10`.

- Allele counts are A=16 and T=4, so `p = 0.8`.
- Expected counts are 6.4, 3.2 and 0.4.
- Chi-square with 1 degree of freedom is 0.625, p = 0.429.
- The exact HWE test gives p = 1.0 (beyond course). The gap shows why the approximation is weak here.

**Mixed ancestry.** `AA=10, AT=0, TT=10` gives `p = 0.5`, expected 5, 10, 5, chi-square 20 and p = 7.7e-6, although each group alone is in equilibrium.

**Fst.** Group frequencies 0.9 and 0.7 with equal sizes give `Hs = (0.18 + 0.42)/2 = 0.30`, `Ht = 0.32`, `Fst = 0.0625`. Frequencies 1 and 0 give `Fst = 1`.

**Two-variant Fst (beyond course).** Add a variant with frequencies 0.02 and 0.00, whose Fst is 0.0101. The mean of ratios is 0.0363. The ratio of sums is 0.0594. A port that differs by this pattern averages the other way.

**Fixation.** `N=1000`: neutral is 0.0005. With `s=0.01` it is 0.0198. With `s=-0.001` it is 3.7e-5. With `s=1e-9` the formula must return 0.0005. Code that evaluates it at `s=0` divides zero by zero.

## Source

- Allele counts, HWE assumptions, outgroup polarization, Fst examples: lecture 18 slides; book ch. 30, pp. 459-464.
- HWE and minor allele frequency as QC filters: book ch. 31, p. 485.
- Drift, selection and fixation table: book ch. 30, pp. 459-461 (Table 30.1).
- Effective size 10,000, bottlenecks and rare alleles: book ch. 29, p. 442; ch. 30, pp. 470-472.
