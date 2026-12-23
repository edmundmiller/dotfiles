# Motif instances

## When this matters

- Filtering motif scan hits or predicted miRNA target sites by conservation.
- Porting or reviewing a branch-length score (BLS) or motif confidence calculation.
- A conservation filter keeps almost everything or almost nothing.

To find unknown motifs, start with [compbio-motif-discovery](../../compbio-motif-discovery/SKILL.md).

## Rules

**BLS.** Find the species that carry the motif. Take the smallest subtree that connects them. Sum its branch lengths once each. Divide by the total tree length, or report substitutions per site. When every species carries it, BLS is 100%.

| Situation                             | Choice                                        | Reason                                                     |
| ------------------------------------- | --------------------------------------------- | ---------------------------------------------------------- |
| Site moved or misaligned in a species | Search a window around the reference position | Sites move by up to hundreds of bases and stay functional  |
| Degenerate motif                      | Accept any match to the consensus             | Changes within the consensus preserve binding              |
| Dense tree with a few misses          | Keep BLS, do not require all species          | Redundant branches are not counted twice                   |
| Choosing a cutoff                     | Use confidence from controls, per motif       | Short and biased motifs are conserved by chance more often |
| Promoters and 3' UTRs                 | Estimate background separately in each        | Background conservation differs by region type             |

**Controls.** Build shuffled motifs for each real motif. They must keep its composition, occur in the target regions about as often (within 20%), differ from each other, and not resemble known motifs, including the one shuffled.

**Confidence** at threshold s is `1 - f_control(s) / f_motif(s)`. Each f is the fraction of that set's instances with BLS at least s. It estimates 1 - false discovery rate. Clamp at 0.

**De novo conservation tests** (for judging a discovered motif). Compare conservation rate in all intergenic regions, intergenic against coding, and upstream against downstream of genes. Correct the rate for composition and small counts. Yeast Gal4 sites were conserved 13% intergenic against 3% coding, while controls showed 2% against 7%.

## Pitfalls

- **Raw counts compared across sets.** Several shuffles have more instances than one motif. Detect it with the toy case below, where raw counts give a negative confidence.
- **One global BLS cutoff for every motif.** Detect it by computing confidence per motif at that cutoff. Values will differ widely.
- **Species counted instead of branches.** Detect it with the tree below, where three different species pairs have different BLS.
- **Summed pairwise distances.** The result can exceed the tree length.
- **Threshold on total branch length from another tree.** A fraction cutoff does not transfer between species sets. Recompute controls after adding or removing species.
- **Window too wide.** Chance matches rise with the window. Controls must use the same window, or confidence is inflated.
- **High BLS from an overlapping element.** A coding exon or noncoding RNA can hold the sequence still. Detect it by stratifying instances by annotation and scoring each stratum against its own controls.
- **Tiny counts at high BLS.** Confidence gets noisy and may drop as s rises. Report the counts next to the ratio.

## Verify on a toy case

Tree `((A:0.1,B:0.1):0.2,(C:0.3,D:0.5):0.1)`. Total length 1.3.

| Species with motif | Subtree length | BLS   | Species fraction |
| ------------------ | -------------- | ----- | ---------------- |
| A                  | 0.0            | 0%    | 25%              |
| A, B               | 0.2            | 15.4% | 50%              |
| A, C               | 0.7            | 53.8% | 50%              |
| C, D               | 0.8            | 61.5% | 50%              |
| A, B, C            | 0.8            | 61.5% | 75%              |
| all                | 1.3            | 100%  | 100%             |

For A, B, C the three pairwise distances sum to 1.6, which exceeds 1.3.

Confidence: the motif has 400 instances and 80 reach the threshold, so f = 0.20. Ten shuffles have 4200 instances in total and 210 reach it, so f = 0.05. Confidence is 1 - 0.05/0.20 = 0.75. About 20 of the 80 are expected to be background. The raw-count error gives 1 - 210/80 = -1.625.

## Source

- BLS: Lecture05 II slide "Computing branch length score"; book 4.7.2, page 90.
- Controls and confidence: Lecture05 II slides "Control motifs" and "Branch length score to confidence".
- De novo tests: Lecture05 II slides "Evaluate conservation within" and "Increase power by testing conservation in many regions"; book 4.7.1, pages 89-90.
