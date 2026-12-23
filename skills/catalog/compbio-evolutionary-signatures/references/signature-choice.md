# Choose the signature

## When this matters

- Someone says a region is "conserved, so it is functional" or "conserved, so it is coding".
- You pick a score for an annotation pipeline.
- A classifier for miRNAs, structured RNAs or new exons returns many hits.

## Rules

Total conservation can be equal in two regions whose function differs. Score the kind of change.

| Claim                                | Evidence that supports it                                                                                                                           | Reason                                                                       |
| ------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| Protein-coding                       | Indels in multiples of three, third-position and synonymous or similar-residue substitutions, sharp edges at splice sites                           | Selection acts on the translated protein                                     |
| Stop-codon read-through              | Coding signature continues past a conserved stop to a second stop, then ends                                                                        | One ORF test stops at the first stop                                         |
| Structured RNA                       | Compensatory changes that keep base pairs, including G-U substitutions                                                                              | Pairing is selected more than each base                                      |
| miRNA gene                           | Conserved hairpin arms with a less conserved loop, plus structure features such as fold-energy z-score and loop asymmetry, combined in a classifier | No single feature is specific enough                                         |
| Regulatory motif                     | Consensus preserved while position moves, with high branch-length score over matched controls                                                       | A factor only needs a site nearby                                            |
| Second function inside a coding exon | Synonymous rate far below the coding null                                                                                                           | Extra selection acts on silent sites                                         |
| None of the above but constrained    | Report "constrained, function unknown"                                                                                                              | About 60% of nonrandom conservation in the fly genome matched no known class |

For a motif found inside coding sequence, score each of the three frame offsets separately.

| Pattern                                    | Call                                      |
| ------------------------------------------ | ----------------------------------------- |
| Conserved in one offset only               | Codon or di-codon usage, so protein level |
| Conserved in all three offsets, one strand | RNA level, such as a miRNA target         |
| Conserved on both strands                  | DNA level                                 |

For read-through, rule out recent nonsense, A-to-I editing and selenocysteine first. A frame-0 excess of extended ORFs and biased stop usage argue against alternative splicing or an independent downstream ORF. In flies, read-through stops were perfectly conserved in 93% of cases against 24% of background, and TGAC was the favoured context.

## Pitfalls

- **Base rate ignored.** The fly genome has 760,355 miRNA-like hairpins and 60 to 100 true miRNAs. Detect it by multiplying the false positive rate by the candidate count before trusting any hit list.
- **Old annotation used as truth.** Two genes annotated as dubious protein-coding genes were miRNA precursors. Detect it by running the other class tests on anything that fails the coding test.
- **One strand or one arm assumed.** Antisense miRNA loci and miRNA* arms can be functional, and the 5' end can be imprecise. A wrong 5' end changes the seed and so the whole target list. Detect it by comparing predicted 5' ends with small RNA reads.
- **Not conserved read as not functional.** Lineage-specific sites exist. Conservation and ChIP evidence were complementary in the fly motif study. Report "no conservation support", not "nonfunctional".

## Verify on a toy case

A hairpin classifier scans 760,355 candidates. Assume 80 are true.

| Setting                                      | False positives | True positives | Precision  |
| -------------------------------------------- | --------------- | -------------- | ---------- |
| False positive rate 0.5%                     | 3801            | at most 80     | below 2.1% |
| False positive rate 0.01%, sensitivity 60/74 | 76.0            | 64.9           | 0.46       |

False positives are (760355 - 80) x rate. The sensitivity of 60/74 is the published rediscovery rate, paired here with an assumed false positive rate. A pipeline that reports "99.5% specificity" as good enough fails this case.

## Source

- Signature classes: Lecture04 slides "Protein-coding sequences tolerate distinctive types of change" and "Evolutionary signatures for diverse functions"; book 4.4, pages 74-77.
- Frame offsets and strand: Lecture05 II slide "Recognizing functional motifs in coding regions".
- Read-through: Lecture05 II slides "Translational read-through"; book 4.5.4, pages 83-86; scribeNotesL05 pages L05-3 to L05-6.
- miRNA: Lecture05 II slides "Computational challenge of miRNA discovery" through "Surprise 4"; book 4.6, pages 86-89.
- Unexplained conservation: book page 77. ChIP against conservation: Lecture05 II slide "Motif confidence selects functional instances".
