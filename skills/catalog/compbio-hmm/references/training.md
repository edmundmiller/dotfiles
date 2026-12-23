# Training

## When this matters

- Fitting or refitting transitions and emissions, or porting a trainer.
- Reviewing parameters with zeros, states that collapsed or swapped, or unstable results across runs.

## Decision table

| Situation                             | Choice                                                                          | Reason                                                                 |
| ------------------------------------- | ------------------------------------------------------------------------------- | ---------------------------------------------------------------------- |
| Trusted labeled paths                 | Count transitions and emissions, then normalize                                 | Counting is the maximum likelihood estimate                            |
| Small or sparse counts                | Add pseudocounts, small (below 1) to only remove zeros, large to encode a prior | A zero becomes an infinite log penalty                                 |
| No labels                             | Baum-Welch (expected counts over all paths)                                     | Each step never lowers `P(x)`                                          |
| No labels, speed matters              | Viterbi training (counts from the best path)                                    | Fast, but it does not maximize `P(x)` and is usually worse             |
| Transition is biologically impossible | Initialize it to 0                                                              | Baum-Welch keeps a zero at zero                                        |
| Some parameters are known             | Fix them and fit the rest                                                       | Prior knowledge constrains what states can become                      |
| Several training sequences            | Sum expected counts over all, then normalize once                               | Averaging per-sequence estimates gives short sequences too much weight |
| Result depends on the start           | Run several initializations, keep the best `P(x)`, report the spread            | EM stops at a local optimum                                            |
| Large model, little data              | Fewer states or tied parameters                                                 | Extra parameters overfit                                               |

Expected counts for one sequence:

```
A_kl   = sum_{i=1}^{N-1} f_k(i) * a_kl * e_l(x_{i+1}) * b_l(i+1) / P(x)
E_k(c) = sum_{i : x_i = c} f_k(i) * b_k(i) / P(x)
a_kl   = A_kl / sum_m A_km          e_k(c) = E_k(c) / sum_d E_k(d)
```

## Pitfalls

- Unseen symbol gets emission 0. Any later sequence with it scores `-inf`. Detect by asserting no unintended zeros after training.
- Identical states at initialization. They get identical updates forever. Detect by comparing state rows after a few iterations, and start them apart.
- Expecting monotone `P(x)` with pseudocounts. The guarantee covers the unsmoothed likelihood. With pseudocounts, track the penalized objective instead (beyond course).
- Monotonicity check missing without pseudocounts. A drop in log `P(x)` means a bug, usually in backward or in the normalization axis.
- State names assumed to persist after unsupervised training (beyond course). States can swap. Name them from their emissions and segment lengths, then evaluate.
- Training likelihood reported as accuracy. It says nothing about labels. Score decoded labels on held-out annotated sequence (beyond course).
- Supervised labels from another tool treated as truth. The model learns that tool's errors.

## Verify on a toy case

Supervised. Sequence `GCAAATGC`, path `BBBPPPBB`, no start or end counts.

|                 | pseudocount 0    | pseudocount 1      |
| --------------- | ---------------- | ------------------ |
| B to B, B to P  | 3/4, 1/4         | 2/3, 1/3           |
| P to B, P to P  | 1/3, 2/3         | 2/5, 3/5           |
| e_B for A C G T | 1/5, 2/5, 2/5, 0 | 2/9, 1/3, 1/3, 1/9 |
| e_P for A C G T | 2/3, 0, 0, 1/3   | 3/7, 1/7, 1/7, 2/7 |

One Baum-Welch step. Casino start values (stay 0.95, fair 1/6 each, loaded 6 at 1/2 and others 1/10), start probabilities held at 0.5, rolls `6 6 1`, no pseudocounts.

- Expected transitions: FF 0.3053, FL 0.0195, LF 0.0899, LL 1.5853. Total 2 = N-1.
- Expected emissions: F sees 6 0.3248 and 1 0.2287. L sees 6 1.6752 and 1 0.7713. Total 3 = N.
- New `aFF = 0.9401`, `aLL = 0.9463`, `eF(6) = 0.5868`, `eL(6) = 0.6847`.
- `P(x)` rises from 0.01498 to 0.14529.
- Faces 2 to 5 now have emission 0 in both states, after a single step.

Pseudocounts. The same step with pseudocount 1 on every transition and emission count lowers `P(x)` from 0.01498 to 0.01415. That is expected, not a bug.

Symmetric start. Set all transitions to 0.5 and both states to emit 1 and 6 at 0.5. After one step both states emit 1 at 1/3 and 6 at 2/3. A second step changes nothing.

## Source

- Counting, pseudocounts, Viterbi training, Baum-Welch, local optima, overtraining, several sequences: Lecture 7 slides and scribe.
- Supervised example and pseudocounts: notes p. 158. Viterbi training and Baum-Welch: pp. 159-161.
- Forcing parameters and parameter tying: pp. 156-157.
