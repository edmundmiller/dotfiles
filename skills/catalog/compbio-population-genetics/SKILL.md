---
name: compbio-population-genetics
description: Reviews genetic variation analyses. Use when building, porting or debugging code for allele frequencies, HWE, Fst, D'/r2 or LOD scores, checking PLINK-style GWAS or eQTL results, inflated Q-Q plots or genome-wide hits, or judging PCA, admixture, f4, selection scan or ancient DNA claims.
---

# Population and medical genetics

This lens settles whether a number computed from genetic variants means what the analysis says it means. The usual causes of a wrong answer are a mislabeled allele, correlated variants treated as independent, shared ancestry mistaken for effect, and an unstated null.

## Write down the model first

State these before coding or judging.

- **Data.** Samples by variants. For each variant, the counted allele, the other allele, the genome build and the strand. Dosage 0, 1 or 2, or phased haplotypes. Missing is its own value, never 0.
- **Samples.** Unrelated individuals, pedigrees or pooled DNA. Ancestry groups. Cases and controls, or a quantitative phenotype.
- **Model.** One of these.
  - Hardy-Weinberg: genotypes `p^2, 2pq, q^2` under random mating, large population, no mutation, migration or selection.
  - Wright-Fisher: next generation's count is `Binomial(2N, p')`, where `p' = p` under drift alone.
  - Association: `y = a + x*b + e` with `x` the dosage, plus covariates.
  - Pedigree linkage: hidden inheritance vector along the chromosome, transitions set by recombination fraction.
- **Null.** What produces the same statistic with no effect. Drift, ancestry, relatedness, linkage disequilibrium, batch and genotyping error all can.

## Route by question

- Are the allele counts, HWE filter, Fst or drift and fixation numbers right? [Allele frequencies](references/allele-frequencies.md)
- Do two variants carry the same information, and is D' or r2 computed correctly? [Linkage disequilibrium](references/linkage-disequilibrium.md)
- Is this GWAS or eQTL hit real, or is it testing, ancestry or coding error? [Association](references/association.md)
- Does a frequency or haplotype pattern reflect history, admixture, selection or damaged DNA? [Structure and selection](references/structure-and-selection.md)
- Is this a family study, and which linkage algorithm and LOD evidence apply? [Pedigree linkage](references/pedigree-linkage.md)

Read one guide. Open a second only for a separate unresolved question.

Related lenses: [null model](../compbio-principle-null-model/SKILL.md), [log-odds scores](../compbio-principle-log-odds-scores/SKILL.md), [HMM](../compbio-hmm/SKILL.md) for forward-backward, [phylogenetics](../compbio-phylogenetics/SKILL.md) for gene trees, [evolutionary signatures](../compbio-evolutionary-signatures/SKILL.md) for between-species selection.

## Non-negotiable checks

- **Allele identity.** Swap the counted allele in a test run. Frequencies become `1-p`, effect signs flip, odds ratios invert, and p-values, r2 and Fst stay the same.
- **Count reconciliation.** Allele counts sum to twice the non-missing diploid samples at each autosomal variant. Sex chromosomes and mitochondria use their own ploidy (beyond course).
- **Stratification.** An association result reports a Q-Q plot and how ancestry and relatedness were handled. Early, steady departure from the diagonal means bias, not discovery.
- **Test count.** The significance rule names the number of tests, counting every variant by phenotype pair that was tried.
- **Independent support.** A claimed association has a replication cohort, or the report says it is unreplicated.
- **Linkage versus LD.** Within-family cosegregation (linkage) and population-level allele correlation (LD) are named separately and not substituted for each other.

## Sources

MIT 6.047 2010: lecture 17 (Daly, medical genetics) and lecture 18 slides (population genetic variation, Sabeti lab). 6.047/6.878 Fall 2015 compiled notes, chapters 29 (pp. 441-455), 30 (pp. 458-474), 31 (pp. 479-491) and 32 (pp. 495-500), using the numbers in the running page headers. Chapter 33 is an empty stub and was not used.
