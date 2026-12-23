# Peaks and replicates

## When this matters

- Reviewing or porting ChIP-seq QC, signal tracks, peak calling or mark binarization.
- Choosing a p-value, eFDR or IDR threshold.
- A port's peak count or QC metric differs from the reference tool.
- Building a read-mapping index or reading bisulfite methylation calls.

## Rules

| Situation                                 | Choice                                                                                     | Reason                                                                                                      |
| ----------------------------------------- | ------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------- |
| ChIP signal vs background                 | Compare to input DNA (no antibody) from the same material                                  | open chromatin fragments more easily, so background is not uniform                                          |
| Expected count in a region                | Local Poisson rate from control (MACS), or conditional binomial (PeakSeq)                  | a genome-wide rate ignores local bias                                                                       |
| Single-end reads in a signal track        | Extend each read 5' to 3' to the estimated fragment length, both strands, control included | the read is one end of a longer fragment                                                                    |
| Fragment length unknown                   | Peak of forward vs reverse 5' cross-correlation                                            | the two strand peaks are offset by the fragment                                                             |
| Library QC                                | Cross-correlation at fragment length at least as high as at read length                    | a read-length peak is what unenriched input looks like                                                      |
| Complexity QC                             | NRF = distinct uniquely mapped reads / all uniquely mapped reads, target >= 0.8 at >= 10M  | low NRF signals PCR duplicates or too little DNA                                                            |
| Multimapping reads                        | Choose and record one of: drop, fraction, random, EM, rescue by mate                       | dropping loses signal, the others can invent peaks                                                          |
| Unmappable regions                        | Treat as missing data                                                                      | zero reads there is not evidence of absence                                                                 |
| Threshold from a control                  | eFDR = peaks(control over ChIP) / peaks(ChIP over control) at the same p cutoff            | the swap estimates how many calls noise produces                                                            |
| Two replicates exist                      | Rank peaks in each and use IDR                                                             | union keeps noise, intersection drops real peaks, and no single p or eFDR cutoff transfers between datasets |
| No replicates                             | Pseudo-replicates by random read split, and say so                                         | they measure sampling noise only, not biological variation (beyond course)                                  |
| Broad marks (H3K27me3, H3K9me3, H3K36me3) | Do not judge a focal peak caller by peak count alone                                       | one domain vs many peaks is ambiguous                                                                       |

Defaults quoted by the course, to be re-derived for your data: drop reads with mean base quality below 10, peak p-value around 1e-5, binarization p < 1e-4.

IDR model in brief: each peak is from a consistent component (mean above 0, correlated between replicates) or a spurious one (mean 0, uncorrelated), fit by EM on rank-derived scores. Local idr is P(spurious | both scores). To control IDR at alpha, sort by local idr and keep the largest set whose mean idr is <= alpha.

## Pitfalls

- **Strict vs inclusive tail.** The peak p-value is defined as P(X >= x). The binarization rule in the same notes is written P(X > x). Detect: test the boundary count in the toy case below.
- **Wrong rate.** A genome-wide lambda over-calls in high-background regions. Detect: print lambda for a called peak in an open region and compare with its control count.
- **Unstranded extension.** Extending minus-strand reads to higher coordinates smears and shifts peaks. Detect: the coverage toy below.
- **Shift off by one.** With inclusive coordinates, a fragment of length f has 5' ends f-1 apart. The read-length artifact sits at r-1. Detect: simulate one fragment and check which number your tool reports.
- **Sharp eFDR cutoffs.** Small threshold changes can change the peak set a lot. Detect: tabulate peak count at 2 or 3 nearby thresholds.
- **IDR as a per-peak cutoff.** A mean-idr rule and a per-peak idr rule keep different sets. Detect: compare both counts.
- **NRF definition drift.** "Distinct positions / reads" is not "positions seen once / reads". Detect: the NRF toy below.
- **Sentinel order in a BWT.** The scribe notes sort `$` first, the book sorts the special characters last. The transforms differ and indexes are not interchangeable. Detect: transform `BANANA$`. Index internals belong to [compbio-alignment](../../compbio-alignment/SKILL.md).
- **Bisulfite conversion.** Unmethylated C converts to U, methylated C does not. Incomplete conversion reads as false methylation, and a genomic C>T variant reads as unmethylated. Detect: compare with untreated sequence, check a known unmethylated control (beyond course).

## Verify on a toy case

Binarization with lambda = 1, threshold 1e-4:

- P(X >= 6) = 5.94e-4, P(X >= 7) = 8.32e-5.
- Rule P(X >= count) < 1e-4: smallest present count is 7.
- Rule P(X > count) < 1e-4: smallest present count is 6.
- With lambda = 2 the two answers are 10 and 9.

Local background: count 7 has p = 8.32e-5 at lambda = 1 and p = 0.0335 at lambda = 3.

eFDR: 400 ChIP peaks and 20 swapped-control peaks at one cutoff give 0.05.

Extension, fragment 6, positions 0-11: a `+` read with 5' end 3 and a `-` read with 5' end 8 both cover 3-8. Coverage is `0 0 0 2 2 2 2 2 2 0 0 0`.

Cross-correlation C(d) = sum over p of fwd[p] * rev[p+d]: fwd {10:5, 30:3} and rev {15:5, 35:3} give C(5) = 34 and 0 at other d in 0-8. Fragment length is 6.

IDR at alpha = 0.05 with local idr [0.01, 0.02, 0.03, 0.10, 0.30]: running means are 0.010, 0.015, 0.020, 0.040, 0.092. Keep 4 peaks. A per-peak idr <= 0.05 rule would keep 3.

NRF for uniquely mapped read positions `a a a b c d e e`: 5/8 = 0.625. Counting only singletons gives 0.375, which is wrong.

BWT of `BANANA$`: `ANNB$AA` with `$` first, `BNN$AAA` with `$` last.

## Source

Book ch. 19: ChIP procedure p. 277, bisulfite p. 278, BWT pp. 278-279, input control p. 279, quality, multimappers and cross-correlation pp. 280-281, NRF p. 281, signal tracks, Poisson and eFDR pp. 281-282, IDR pp. 282-283, binarization p. 285. Lecture 14 slides "Peak calling" and "Data binarization", scribe `lecture14_scribe_notes` (BWT, binarization).
