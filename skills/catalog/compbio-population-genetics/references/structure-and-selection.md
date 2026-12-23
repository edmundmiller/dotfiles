# Population structure, admixture and selection

## When this matters

Reading a PCA or clustering plot, testing for gene flow, dating admixture, running or reviewing a selection scan, or processing ancient DNA.

## Structure and history

| Question                           | Method                                         | Caveat                                                                                 |
| ---------------------------------- | ---------------------------------------------- | -------------------------------------------------------------------------------------- |
| How do samples relate?             | PCA                                            | Separate bounded mixing populations can give significant-looking components by chance. |
| Where does a new group sit?        | Project it onto components fit on other groups | The axes describe the fitting set only.                                                |
| How many clusters?                 | STRUCTURE-style clustering                     | It over-fits, and database composition biases the clusters.                            |
| Do four populations fit this tree? | f4: average of `(p1-p2)*(p3-p4)` over SNPs     | Zero is expected if (1,2) and (3,4) are clades.                                        |
| Is that average nonzero?           | Block jackknife standard error (beyond course) | Linked SNPs are not independent.                                                       |
| When did admixture happen?         | Ancestry tract lengths                         | Recombination shortens tracts each generation.                                         |

Array SNPs chosen from some populations miss variation private to others. State the ascertainment panel before comparing diversity or Fst.

## Selection signals

| Signal                                    | Statistic                                   | What else produces it                                                          |
| ----------------------------------------- | ------------------------------------------- | ------------------------------------------------------------------------------ |
| Low diversity, many rare alleles          | Tajima's D                                  | Population growth after a bottleneck.                                          |
| Excess high-frequency derived alleles     | Fay and Wu's H                              | Wrong ancestral allele calls (beyond course).                                  |
| Unusual differentiation                   | Fst outliers                                | Drift in small or bottlenecked groups.                                         |
| Long haplotype at high frequency          | iHS, XP-EHH, long-range haplotype test      | Low local recombination.                                                       |
| Protein changes between species           | Ka/Ks                                       | See [evolutionary signatures](../../compbio-evolutionary-signatures/SKILL.md). |
| Frequency outside every ancestral mixture | Compare with admixture model                | A missing source population.                                                   |
| Many small shifts across trait SNPs       | Polygenic score of allele frequency changes | Residual stratification in the GWAS effects (beyond course).                   |

Rules for a scan:

- Build the null from genome-wide values or neutral simulations under a fitted demography, not from a textbook distribution. See [null model](../../compbio-principle-null-model/SKILL.md).
- Combine signals to localize a variant. They are nearly independent under neutrality and correlate under selection. The course composite sums `log P(causal | statistic)` over tests.
- Do not call the top SNP causal. Linked SNPs hitchhike.
- Match the test to the timescale. Ka/Ks reaches back millions of years. Frequency and haplotype tests see only the last few hundred thousand years, haplotype tests the most recent (beyond course).

## Ancient DNA

| Property                      | Handling                                                                                         | Reason                                                         |
| ----------------------------- | ------------------------------------------------------------------------------------------------ | -------------------------------------------------------------- |
| Reads about 37 bp             | Expect many reads that cannot separate archaic from modern                                       | Humans and Neanderthals differ about once per 600 to 1000 bp.  |
| Cytosine deamination          | Trim, rescale or mask read ends, C-to-T at 5' and G-to-A on the other end                        | Damage concentrates in the first and last 10 bases.            |
| Excess transitions            | Check the transition to transversion ratio, or use transversions only (the latter beyond course) | Damage creates transitions.                                    |
| Contamination                 | Measure with diagnostic mitochondrial sites                                                      | Modern human DNA matches the reference.                        |
| Reference choice              | Consider an outgroup reference (the course used chimpanzee)                                      | A human reference biases reads toward particular human groups. |
| Error above polymorphism rate | Query known SNP sites rather than call new variants                                              | Most novel differences are errors.                             |

## Pitfalls

- **f4 sign depends on argument order.** Swapping populations 1 and 2 negates it. Write the order next to the number.
- **Nonzero f4 names no direction.** It rejects the tree. It does not say which population received gene flow.
- **Sign lost in text extraction.** The book's f4 line prints without minus signs (p. 444). Use `(p1-p2)*(p3-p4)`.
- **Clusters read as discrete types.** Most common variants are polymorphic in every population, and most variation is within continents.
- **Selection claimed from one statistic.** Require a second signal and a demographic null.

## Verify on a toy case

**f4.** Allele frequencies at three SNPs for populations 1 to 4:

| SNP | p1  | p2  | p3  | p4  | product |
| --- | --- | --- | --- | --- | ------- |
| a   | 0.9 | 0.5 | 0.8 | 0.4 | +0.16   |
| b   | 0.1 | 0.4 | 0.2 | 0.6 | +0.12   |
| c   | 0.7 | 0.6 | 0.3 | 0.4 | -0.01   |

The mean is 0.09. With populations 1 and 2 swapped it is -0.09. A real call needs many SNPs and a standard error.

**Composite.** Posteriors 0.001, 0.005, 0.023 and 0.005 sum to -9.24 in log10. Code using natural logs returns a different number with the same ranking.

**Tract dating.** About 100 generations since mixture leaves tracts near 1 cM (`1/100` Morgan, ignoring mixture proportion, beyond course).

## Source

- PCA and clustering cautions: book ch. 29, pp. 443 and 452. PCA of admixed groups and tract dating: ch. 30, pp. 473-474.
- Four population test, India ascertainment, chunk-size dating: book ch. 29, pp. 443-445.
- Selection signals and composite: lecture 18 slides; book ch. 30, pp. 465-469; ancestry-model and height examples: ch. 29, pp. 450-451.
- Variation within continents: book ch. 30, p. 471.
- Ancient DNA: book ch. 29, pp. 452-454.
