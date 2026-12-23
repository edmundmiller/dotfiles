# Linkage disequilibrium

## When this matters

Implementing or porting D, D' or r2. Choosing tag SNPs, pruning or clumping thresholds, or an imputation panel. Reading "this SNP is causal" from a lead variant. Estimating the age of a mutation from haplotype length.

## Definitions

With two biallelic loci, haplotype frequencies `P11, P12, P21, P22`, and allele frequencies `pA = P11 + P12`, `pB = P11 + P21`:

```text
D    = P11*P22 - P12*P21  =  P11 - pA*pB
Dmax = min(pA*(1-pB), (1-pA)*pB)          if D > 0
Dmax = min(pA*pB, (1-pA)*(1-pB))          if D < 0
D'   = |D| / Dmax
r2   = D^2 / (pA*(1-pA)*pB*(1-pB))
```

## Rules

| Situation                                                            | Choice                                                                             | Reason                                                              |
| -------------------------------------------------------------------- | ---------------------------------------------------------------------------------- | ------------------------------------------------------------------- |
| "Can one variant stand in for another?" (tagging, clumping, proxies) | r2                                                                                 | It measures how well one allele predicts the other.                 |
| "Has recombination broken these apart?" (haplotype blocks, history)  | D'                                                                                 | It is 1 whenever one of the four haplotypes is absent.              |
| Input is unphased genotypes                                          | Phase first or estimate haplotype frequencies, and say which (EM is beyond course) | Double heterozygotes do not reveal their haplotypes.                |
| Tool reports genotype-correlation r2                                 | Do not compare it digit for digit with haplotype r2 (beyond course)                | They agree in expectation under random mating only.                 |
| Choosing tags or an imputation panel                                 | Use a reference panel matching the study ancestry                                  | LD differs between populations, and African samples need more tags. |
| Multi-marker haplotype tags                                          | Use a haplotype predictor only where its LD with the target is well supported      | Otherwise the tags overfit the reference panel.                     |
| Recombination decay of LD                                            | `D_t = D_0 * (1-r)^t`                                                              | Each generation removes a fraction `r`.                             |
| Lead GWAS SNP                                                        | Treat it as a pointer to an LD region                                              | Nearby correlated SNPs explain the signal as well.                  |

## Pitfalls

- **Wrong Dmax for negative D.** The lecture 18 slides and the book give only `min(P(A1B2), P(A2B1))`, which holds for positive D. Detect it with the third toy case below.
- **Dropped sign or dropped minus.** D is signed and its sign flips when one allele is relabeled. D' as `|D|/Dmax` and r2 must not change. Test by relabeling.
- **D' = 1 read as "perfect proxy".** It can come with r2 near 0. The book's "D' = 1 is full linkage" (p. 464) does not mean correlated alleles.
- **Rare variants.** D' is unstable and often 1 when a haplotype is unobserved by chance (beyond course). Require a minimum allele count.
- **Float overshoot.** D' can come out as 1.0000000000000007. Compare with a tolerance before asserting `<= 1`.
- **Monomorphic locus.** Both measures divide by zero. Skip and report it.
- **Uniform recombination assumed.** Hotspots and cold spots make haplotype length a biased clock. Use a genetic map in cM, not bp distance, when dating.
- **Cosegregation called LD.** The book (p. 481) calls within-pedigree cosegregation "linkage disequilibrium". That is linkage. LD is measured across a population.

## Verify on a toy case

| P11, P12, P21, P22 | D     | D'   | r2     |
| ------------------ | ----- | ---- | ------ |
| 0.4, 0.1, 0.1, 0.4 | +0.15 | 0.60 | 0.36   |
| 0.3, 0.5, 0.2, 0.0 | -0.10 | 1.00 | 0.25   |
| 0.6, 0.2, 0.2, 0.0 | -0.04 | 1.00 | 0.0625 |
| 0.9, 0.0, 0.0, 0.1 | +0.09 | 1.00 | 1.00   |

The third row separates correct code from the slide formula, which returns `D' = 0.04/0.16 = 0.25`. All four haplotype rows must give the same D' and r2 after swapping the alleles at either locus.

**Decay.** `D_0 = 0.25` after 10 generations is 0.150 at `r = 0.05` and 0.0141 at `r = 0.25`. Half-lives are 13.5 and 2.4 generations.

**Phase.** A sample heterozygous at 3 sites has `2^(3-1) = 4` possible haplotype pairs. Genotypes alone cannot choose among them.

## Source

- D, D', Dmax as given, worked examples, decay curves: lecture 18 slides (LD section); book ch. 30, pp. 464-465. The sign-dependent Dmax is the standard definition (beyond course).
- Phase ambiguity: lecture 17 slides.
- Tagging, population transfer, about 300,000 tags, imputation with MACH and IMPUTE: lecture 17 slides.
- Haplotype length, recombination hotspots: book ch. 29, p. 442.
- Lead SNP as a pointer to an LD region: book ch. 31, pp. 486-489.
