# Implementation and porting

## When this matters

- Porting or rewriting an HMM kernel, or diffing it against a reference tool.
- Output is 0, `-inf` or `nan`, paths differ at boundaries, or scores drift.

## Rules

| Situation                                          | Choice                                                                                         | Reason                                                                                  |
| -------------------------------------------------- | ---------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| Viterbi                                            | Add logs and take max                                                                          | Products underflow, and max commutes with log                                           |
| Forward or backward                                | Log-sum-exp, or rescale each position                                                          | Log of a sum is not a sum of logs                                                       |
| Scaled forward                                     | Divide column `i` by `c_i = sum_k f_k(i)`, then `log P(x) = sum_i log c_i` (plus the end term) | Values stay near 1                                                                      |
| No end state                                       | `b_k(N) = 1`                                                                                   | Any state may be last                                                                   |
| Explicit end state                                 | `b_k(N) = akE`, `P(x) = sum_k f_k(N) * akE`                                                    | The exit probability is part of the path                                                |
| Zero probability                                   | Keep it as `-inf`, and make log-sum-exp of all `-inf` return `-inf`                            | A naive version returns `nan`                                                           |
| Score only                                         | Keep one forward column, O(K) memory                                                           | No traceback needed                                                                     |
| Viterbi path or posteriors                         | O(KN) table                                                                                    | 8 states over 250 Mb is 2 GB of one-byte backpointers, or 32 GB for float64 `f` and `b` |
| Several chromosomes or reads                       | Initialize, terminate and trace back per sequence                                              | Concatenation invents transitions                                                       |
| Splitting one sequence into chunks (beyond course) | Overlap chunks and compare labels against an unsplit run                                       | Forward and backward carry information across the cut                                   |

## Settle these against the reference before matching output

- Start probabilities. Given values, the stationary distribution, or omitted (some worked examples treat the start as 1).
- End state. Present or not.
- Tie break. Which predecessor and final state win an exact tie. The course leaves `argmax` unspecified.
- `N`, IUPAC codes, soft-masked lowercase (beyond course). Skipped, split the sequence, or marginalized (emission 1 in every state).
- Log base and units. Nats or bits.
- Number formats. float32 versus float64, fixed-point scores.

Compare paths exactly and log scores within a stated tolerance.

## Pitfalls

- Transposed transitions. A symmetric matrix such as the casino hides it. Detect with an asymmetric one, where transposed rows no longer sum to 1.
- Backward emission off by one. The term is `e_l(x_{i+1})`, the next symbol in the next state. Detect with the identity `sum_k f_k(i) * b_k(i) = P(x)` at each `i`.
- Copying formulas from the course text. Notes eq. 8.12 (p. 153) writes the emission with state `k` where it must be `l`. The scribe backward formula is garbled. Page 143 labels `sum_k f_k(N)` as `P(x, path*)`, but it is `P(x)`.
- Copying printed example numbers into tests. Several are wrong. Use the corrected values below.
- Testing only short inputs. Underflow is invisible there.

## Verify on a toy case

Casino. Start 0.5 each, stay 0.95, switch 0.05. Fair emits each face with 1/6. Loaded emits 6 with 1/2, others with 1/10. Rolls `6 6 1`.

| i   | f_F      | f_L     | V_F        | V_L       | b_F     | b_L      |
| --- | -------- | ------- | ---------- | --------- | ------- | -------- |
| 1   | 1/12     | 1/4     | 1/12       | 1/4       | 32/1125 | 227/4500 |
| 2   | 11/720   | 29/240  | 19/1440    | 19/160    | 49/300  | 31/300   |
| 3   | 37/10800 | 13/1125 | 361/172800 | 361/32000 | 1       | 1        |

- `sum_k f_k(i) * b_k(i) = 809/54000` at all three positions.
- Scaling factors are 1/3, 49/120, 809/7350. Their product is `809/54000`, natural log -4.2009.

Transpose check. States B, P with start 0.625, 0.375. B to B .85, B to P .15, P to B .25, P to P .75. B emits .25 each. P emits A .15, T .13, G .30, C .42. For `GCA`, `P(x) = 0.017379`. The transposed matrix gives 0.017132, with row sums 1.1 and 0.9.

End state check. Same model, end probabilities B 0.1 and P 0.2, each transition row multiplied by one minus its end probability. `P(x) = 0.0016787`. Leaving out the end term gives 0.0127192.

Underflow. Casino with rolls `123456` repeated. In float64 the naive forward `P(x)` becomes exactly 0 at length 407. At length 57 it is already below the float32 range. At length 6000 log-sum-exp gives `log P(x) = -10986.39` and log Viterbi gives -11058.96.

## Corrected course values

| Quantity                        | Printed                                  | Correct                                         |
| ------------------------------- | ---------------------------------------- | ----------------------------------------------- |
| Casino `1215621624`, all fair   | slides 0.5e-9 (notes 5.2e-9 is right)    | 5.21e-9                                         |
| Same rolls, path `FFFFLLLLFF`   | slides 2.8e-10 (notes 4.67e-11 is right) | 4.68e-11                                        |
| Casino `1665626636`, all loaded | slides 0.5e-7                            | 4.92e-7                                         |
| `GCAAATGC`, path `BBBPPPBB`     | 6.7e-7                                   | 3.70e-8 with the B/P model above, no start term |

The last row is a parameter mix-up. The printed 6.7e-7 uses P emissions A .42, T .30, G .13, C .15, while the all-background (4.9e-6) and all-P (9.3e-7) paths beside it use the table above. Paths are comparable only under one parameter set.

## Source

- Recurrences, initialization, termination, complexity, logs and scaling: Lecture 6 and 7 slides, notes pp. 141-144 and 150.
- Backward with `b_k(N) = ak0` for an end state: Lecture 7 slides. Initialization to 1 and use of forward-direction transitions: notes pp. 153-154.
- Row-sum convention `sum_k ajk = 1`: Lecture 7 scribe. The Lecture 6 scribe says columns, under the opposite reading.
- Worked values: Lecture 6 slides, notes pp. 135-139.
