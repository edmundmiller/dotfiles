# Decoding

## When this matters

- Choosing what a tool should output, or explaining why two outputs disagree.
- Reviewing a claim of the form "the model says this region is X with probability p".

## Decision table

| Question                                                       | Compute                                                                    | Reason                                               |
| -------------------------------------------------------------- | -------------------------------------------------------------------------- | ---------------------------------------------------- |
| How probable is this annotation with this sequence?            | Joint `P(x, path)`                                                         | Just multiply start, emissions and transitions       |
| Does the model explain `x`, or which of two models does?       | Forward `P(x)`, as a log ratio against the other model                     | It sums over every path                              |
| One consistent segmentation or gene structure                  | Viterbi path                                                               | It is the single most probable legal path            |
| Most accurate label at each position, or a per-base confidence | Posterior from forward-backward                                            | It weighs all paths through that state               |
| Posterior accuracy and a legal path                            | Viterbi, or a constrained maximum expected accuracy decode (beyond course) | Per-position argmax ignores transitions              |
| Remote homology score                                          | Forward, as HMMER does, not Viterbi                                        | Many weak alignments together can be strong evidence |
| How stable is the parse?                                       | Compare Viterbi with posterior, or sample paths                            | Disagreement marks regions the model cannot settle   |

A CRF has the same forward and Viterbi analogs, so the same table applies.

## Pitfalls

- Using the Viterbi score as `P(x)`. It is close only when one path holds most of the mass. Detect by computing both and reporting the ratio. The gap grows with length.
- Shipping the posterior argmax path as an annotation. It can use a forbidden transition. Detect by checking every adjacent pair for `akl = 0`.
- Multiplying per-position posteriors to get the probability of a segment. Neighbors are not independent. Compute the segment's joint probability from forward, the segment's transitions and emissions, and backward.
- Calling a Viterbi and posterior disagreement a bug. They optimize different things. It becomes a bug only if brute force on a short input disagrees with either.
- Judging a path by how small its probability is. Every long path is tiny. Compare it with alternatives.
- Expecting a rare or short feature to appear in the Viterbi path. Switching costs can keep it out while the posterior is clearly raised. Inspect the posterior track before concluding there is no signal.

## Verify on a toy case

Illegal posterior path. States A, B, C, one symbol emitted with probability 1. Start A 0.4, B 0.3, C 0.3. Transitions A to A, B to C, C to C, each with probability 1. Observe two symbols.

| Path | Probability |
| ---- | ----------- |
| AA   | 0.4         |
| BC   | 0.3         |
| CC   | 0.3         |

- Viterbi path is `AA`.
- Posterior at position 1 is A 0.4, B 0.3, C 0.3, so argmax is A.
- Posterior at position 2 is A 0.4, C 0.6, so argmax is C.
- The posterior path `AC` has probability 0, because `aAC = 0`. The product of the two marginals, 0.24, is also wrong.

Viterbi share. Fair/loaded casino (stay 0.95, start 0.5 each, loaded die rolls 6 with probability 0.5 and each other face 0.1), rolls `6 6 1`:

- `P(x) = 809/54000 = 0.014981`.
- Viterbi path `LLL`, probability `361/32000 = 0.011281`, which is 75.3% of `P(x)`.
- Posterior of loaded at positions 1, 2, 3 is 0.842, 0.833, 0.771.

On the rolls `123456` repeated, the Viterbi log probability (natural log) is 7.6 below `log P(x)` at length 600 and 72.6 below at length 6000.

## Source

- Viterbi and forward recurrences, Viterbi as a cheap but incorrect stand-in for `P(x)`: Lecture 6 slides, notes pp. 141-144.
- Posterior decoding, backward algorithm, invalid posterior paths, choosing between decoders: Lecture 7 slides, notes pp. 152-155.
- Forward scoring in HMMER, path sampling: notes pp. 162-163. CRF analogs: Lecture 8 slides.
