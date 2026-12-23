# Structured RNA screens

## When this matters

You are building or reviewing a genome scan for structured ncRNAs, or someone calls a locus functional because it "folds well".

## Signals

| Signal                                            | What it measures                                                                    | Limit                                                                    |
| ------------------------------------------------- | ----------------------------------------------------------------------------------- | ------------------------------------------------------------------------ |
| `z = (m - mu) / sigma`                            | Native MFE `m` against MFEs of random sequences with the same length and GC content | Negative is more stable than random. It says nothing about conservation. |
| SCI                                               | Whether homologs share one fold                                                     | Needs an alignment with variation.                                       |
| SVM on z and SCI (RNAz)                           | Combined classifier                                                                 | Its probability depends on the training set.                             |
| Structural vs non-structural phylo-SCFG (EvoFold) | Which of two models explains the alignment                                          | Only as good as both models.                                             |
| Family rules (stem length, hinge, box motifs)     | A specific ncRNA class                                                              | Misses members outside the rules.                                        |

## Rules

| Situation                       | Rule                                                                                  | Reason                                                               |
| ------------------------------- | ------------------------------------------------------------------------------------- | -------------------------------------------------------------------- |
| Building the random background  | Match length and GC at least. Prefer dinucleotide-preserving shuffles (beyond course) | Stacking energy depends on neighboring bases.                        |
| Shuffling alignments            | Keep the conservation and gap pattern (beyond course)                                 | A broken alignment makes the null too easy.                          |
| Unknown strand                  | Score both strands and count both as tests                                            | GU pairs do not survive reverse complementing.                       |
| Choosing windows                | Use several sizes and report the choice                                               | Small windows find punctate signal, large ones hold long structures. |
| Thresholds                      | Set from the false positive rate on shuffled input at the same scale                  | A score cutoff alone has no error rate.                              |
| Scanning only conserved regions | State it as the search space                                                          | Lineage-specific and poorly conserved RNAs are invisible.            |
| Reporting hits                  | Split known from novel, then validate a sample                                        | Known members give a recall check, not a precision estimate.         |

## Pitfalls

- **Empirical p-value floor.** With `N` shuffles the smallest honest value is `1/(N+1)`. Detect p-values of 0 or many ties at the floor.
- **Gaussian tail assumed for z.** Check the shuffled MFE distribution before turning z into a p-value.
- **Base rate ignored.** A small false positive rate over many windows outnumbers the true hits.
- **Overlapping windows and two strands counted as separate loci.** Merge intervals before counting.
- **"6% of conserved regions are structured" quoted as fact.** It is a classifier's prediction rate, and the notes warn of many false positives.
- **Repeats, low complexity and GC-rich regions.** Stratify hit rate by GC and repeat overlap (beyond course).

## Verify on a toy case

- `m = -30`, shuffled mean -20, SD 4 gives `z = -2.5`.
- With 100 shuffles the minimum empirical p is `1/101 = 0.0099`. Bonferroni at 0.05 over 30,000 tests needs `p <= 1.67e-6`, so at least 599,999 shuffles. Use an FDR method or a fitted tail instead, and state which.
- Illustrative rates: 100,000 windows, 1% truly structured, sensitivity 0.8, false positive rate 0.05. True hits 800, false hits 4,950, precision 0.139.
- Strand: `GGGAAAUUU` folds to `(((...)))`, 3 pairs. Its reverse complement `AAAUUUCCC` reaches 1 pair (Watson-Crick plus GU, hairpin length at least 3). A strand-blind screen gives different answers on the two.

For calibration, the course's published screen: about 5% of the best conserved noncoding regions were scanned and 6.6% were predicted structured, about 30,000 elements. A miRNA precursor filter (stem of at least 20 pairs, mean z below -3.5, a 22 nt window above 95% identity) gave 312 candidates, 109 of them known. An H/ACA snoRNA filter gave 137 candidates, and 3 of 5 tested were seen on Northern blots.

See [null model](../../compbio-principle-null-model/SKILL.md) for choosing the background.

## Source

- z-score, SVM, shuffle background by GC and length: deck "Structural RNA gene finder: RNAz", book pp. 183-184.
- EvoFold models: book p. 185.
- Screen numbers: deck "A map of structural RNAs in human", "Searching for miRNA precursors", "Searching for H/ACA snoRNAs", book p. 187.
- Window size tradeoff: book p. 208.
