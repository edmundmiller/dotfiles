# Constraint tests

## When this matters

- Thresholding phastCons, phyloP or a similar track to call elements.
- Choosing which species to align.
- Reviewing "X% of the genome is under selection" or "this window has no synonymous changes".
- Interpreting a dN/dS (Ka/Ks) value.

## Rules

| Question                                              | Choice                                                                              | Reason                                                |
| ----------------------------------------------------- | ----------------------------------------------------------------------------------- | ----------------------------------------------------- |
| Is the rate reduced?                                  | Estimate the rate ratio (omega) and a log odds against neutral                      | Gives effect size and evidence                        |
| Is the substitution pattern unusual at a normal rate? | Also fit the stationary distribution (pi)                                           | A site that only swaps C and G is constrained in kind |
| Overlapping function in a coding exon                 | Codon model with separate synonymous and nonsynonymous scales against a coding null | The null must already expect protein constraint       |
| Is a gene under purifying or positive selection?      | Report the nonsynonymous and synonymous rates, not only their ratio                 | Either one can move the ratio                         |
| Fraction of genome constrained                        | Subtract a neutral score distribution (ancestral repeats) from the genome-wide one  | The excess is estimable even where curves overlap     |
| Which elements are constrained                        | Threshold at a stated false discovery rate                                          | The fraction above does not say which bases           |
| Single bases or short sites                           | Sitewise scores, more species                                                       | Windows blur them                                     |

**Species.** Too close and nothing differs. Too distant and alignment fails or the function has diverged. Several related species that add branch length beat one distant species. With 29 mammals the average site has about 4.5 substitutions.

**Null.** Fit neutral or coding null rates on large data. State whether it is genome-wide, per chromosome or per gene. See [compbio-phylogenetics](../../compbio-phylogenetics/SKILL.md) for the models.

## Pitfalls

- **Fraction estimate presented as a catalogue.** With human, mouse, rat and dog, 12-mer pi scores estimated 4.2% constraint but detected none at 5% FDR. With 29 mammals the figures were 7.1% estimated and 1.5% of k-mers detectable. Detect it by asking for the number of elements that pass FDR.
- **Threshold from the score histogram alone.** Neutral sequence is sometimes conserved by chance. Detect it by running the same threshold on ancestral repeats and reporting the pass rate.
- **Coverage differs between foreground and background.** Ancestral repeats averaged 11.4 aligned species against 20.9 for exons. Detect it by stratifying scores by aligned depth.
- **Sliding-window dips.** A reported synonymous-rate dip in BRCA1 was later attributed to the sliding-window analysis. Detect it by testing fixed, predeclared regions, and by correcting for the number of window positions.
- **Multiple testing.** A 3 Gb genome holds 2.5e8 non-overlapping 12-mers. A p of 4e-5 is then weak.
- **Perfect identity read as proof.** Recently diverged species leave no time for change. Detect it by computing the expected substitutions under the null first.
- **High dN/dS read as positive selection.** Constraint on synonymous sites lowers the denominator. Detect it by comparing the synonymous rate with the null before reading the ratio.
- **Alignment artifacts.** Misaligned or paralogous sequence changes the rate. Check [correspondence](correspondence.md) before explaining an outlier.

## Verify on a toy case

Model substitutions in a 12 bp window as Poisson. Test the observed count against the neutral expectation, one-sided. This ignores rate variation and is only for checking power.

| Neutral rate per site | Expected | Observed | Rate ratio | P(count at most observed) |
| --------------------- | -------- | -------- | ---------- | ------------------------- |
| 0.5                   | 6        | 3        | 0.5        | 0.151                     |
| 4.5                   | 54       | 27       | 0.5        | 3.7e-5                    |

The effect size is identical. Only the deeper tree can detect it. Testing 2.5e8 windows at 3.7e-5 expects about 9,300 chance hits, so even the deep tree needs an FDR step.

With a nonsynonymous scale of 0.2, a synonymous scale of 1.0 gives a ratio of 0.20. A synonymous scale of 0.25 gives 0.80, and 0.15 gives 1.33. The protein is equally constrained in all three.

The chance one neutral site shows no substitution at 4.5 per site is exp(-4.5) = 0.0111.

## Source

- Ka/Ks: Lecture05 III slide "Fast and slow evolving genes". The synonymous-constraint effect on the ratio follows from the excess constraint model.
- Omega and pi: Lecture05 II slide "Detecting rates and patterns of selection"; book 4.2.2, pages 67-68.
- Species choice: book 4.1.2, pages 65-66, and page 67.
- Excess constraint model: Lecture05 II slides "Measuring synonymous rates" and "Modeling excess constraint"; book 4.3, pages 68-71.
- Genome fraction and coverage: book 4.3.3, pages 71-73. Power: Lecture05 II slide "Increase in power from HMRD to 29 mammals".
- BRCA1: Lecture05 II slide "Example: BRCA1 alternative translation start"; book page 73.
