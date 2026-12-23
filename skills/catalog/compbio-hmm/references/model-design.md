# Model design

## When this matters

- Designing or reviewing a segmenter or caller (CpG islands, chromatin states, gene structure).
- Calls are fragmented, too short, structurally impossible, or blind to a signal you can see.
- Someone claims one model is better because it scores the data higher.

## Decision table

| Situation                               | Choice                                                                                      | Reason                                                                                      |
| --------------------------------------- | ------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------- |
| Fixed, known intervals to classify      | Log-likelihood ratio of model versus background, no HMM                                     | There are no boundaries to infer                                                            |
| Unknown boundaries in a long sequence   | HMM with one state group per class                                                          | Window scans must try every length                                                          |
| Signal is in adjacent bases (CpG)       | Augment states, e.g. `A+ C+ G+ T+ A- C- G- T-`, or condition emissions on the previous base | Composition-only emissions cannot see that C is followed by G                               |
| Signal is a k-mer (codons, hexamers)    | Carry k-1 bases of context in the state                                                     | State count grows as classes × 4^(k-1), so codons need 32 and dicodons 2048 for two classes |
| Many parameters, little labeled data    | Tie parameters, e.g. one `+` to `-` switch probability for all bases                        | Fewer free values overfit less                                                              |
| Short fixed signal (GT donor)           | Dedicated states that emit one base with probability 1                                      | The order is enforced by the topology                                                       |
| Segment length is not geometric         | Chain of n states, or a semi-Markov (generalized) HMM                                       | A single self-loop always makes length 1 the most likely                                    |
| Coding frame must survive introns       | Separate intron states per codon phase                                                      | The next exon has to resume at the right position                                           |
| Both strands                            | Mirrored state sets in one model                                                            | Decoding each strand separately leaves overlapping calls with no way to resolve them        |
| A few evidence tracks                   | Joint emission table over the tuple                                                         | No independence assumption, but the table grows combinatorially                             |
| Many roughly independent tracks         | Naive Bayes product of per-track emissions                                                  | Scales, and counting still gives the estimates                                              |
| Many dependent tracks with labeled data | Conditional random field                                                                    | Arbitrary features of `x`, at the cost of harder training                                   |

The 8-state CpG model emits one letter per state, so the transitions hold the information. It is still hidden, because `A+` and `A-` emit the same `A`.

## Lengths

With self-transition `p`, a segment has length L with probability `(1-p) * p^(L-1)`. Mean length is `1/(1-p)`. To target mean L, set `p = 1 - 1/L`, then check that the geometric shape matches the observed length histogram.

A chain of n such states gives `C(L-1, n-1) * p^(L-n) * (1-p)^n`, a negative binomial with minimum length n. A semi-Markov model draws the length from any distribution and sets `akk = 0`. Bound the maximum duration, because unbounded durations are much slower.

## Pitfalls

- Comparing `P(x)` between a small and a large model on the training data. The larger one tends to win by overfitting. Detect by scoring held-out sequence (beyond course).
- Reading a raw probability as evidence. `P(x)` shrinks with length. Compare against a background model on the same `x`.
- Geometric lengths forced onto exons or genes. Detect by plotting predicted against annotated length histograms.
- Correlated tracks multiplied as independent. The same evidence counts twice and posteriors become overconfident. Detect by checking calibration, or by dropping one track and seeing posteriors move far more than accuracy.
- Impossible structures allowed by nonzero transitions. Detect by listing every `akl > 0` and asking whether biology permits it.
- Reporting only per-base or exon accuracy for gene models. Report sensitivity and precision at exon and gene level. Gene-finding papers often call precision "specificity" (beyond course). In the course table, CONTRAST with ESTs has exon sensitivity 93.9 but gene sensitivity 65.4 and gene specificity 46.2.
- Treating a tidy model as complete. Alternative splicing, nested genes and overlapping genes break the one-label-per-base assumption.

## Verify on a toy case

Memory. Use the course's CpG island (`+`) and background (`-`) Markov chain tables. Rows are the previous base.

| row, columns A C G T | `+`                 | `-`                 |
| -------------------- | ------------------- | ------------------- |
| C                    | .171 .368 .274 .188 | .322 .298 .078 .302 |
| G                    | .161 .339 .375 .125 | .248 .246 .298 .208 |

Sum `log2(a+ / a-)` over adjacent pairs.

- `CGCG`: CG 1.813, GC 0.463, CG 1.813. Total 4.09 bits.
- `CCGG`: CC 0.304, CG 1.813, GG 0.332. Total 2.45 bits.
- A composition-only model (C .42, G .30 versus .25 each) scores both strings 2.02 bits.

The published C row of `+` sums to 1.001. Decide whether to renormalize or to match the reference exactly.

Lengths. `p = 0.75` gives mean 4, `p = 0.85` gives 6.67, `p = 0.999` gives 1000 with median about 693. With B to P = 0.15 and P to B = 0.25, the long-run fraction in P is `0.15/0.40 = 0.375`. A promoter model that labels 37.5% of a genome is wrong.

Double counting. Prior odds 1:9 and one track with likelihood ratio 6 give posterior 0.4. Adding an exact copy of the track gives odds 36:9 and posterior 0.8 with no new information.

## Source

- Log-likelihood windows, GC-rich model and state augmentation: Lecture 6 slides. CpG chain tables: Lecture 7 slides.
- Memory and state counts: notes pp. 144-145. CpG 8-state model and parameter tying: pp. 155-157.
- Geometric, negative binomial and generalized HMMs: p. 145. Semi-Markov cost, GENSCAN phases and strands: p. 162.
- Signal states, composite emissions, naive Bayes, CRFs, strand idea, CONTRAST table: Lecture 8 slides and scribe, notes pp. 166-171.
