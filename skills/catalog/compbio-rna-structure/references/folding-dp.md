# Folding DP: porting and debugging

## When this matters

You are writing, porting or reviewing a folding recursion, or two implementations give different scores, structures or probabilities.

## Recurrences

Nussinov and McCaskill (pair model, `m` = minimum hairpin length, `k` needs `k-i-1 >= m`):

```
E[i,j] = min(E[i+1,j], min_k E[i+1,k-1] + E[k+1,j] + beta(i,k))        empty interval: 0
Z[i,j] = Z[i+1,j] + sum_k Z[i+1,k-1] * Z[k+1,j] * exp(-beta(i,k)/RT)   empty interval: 1
p(i,j) = Zout[i,j] * Z[i+1,j-1] * exp(-beta(i,j)/RT) / Z[1,n]
```

`Zout[i,j]` sums over everything outside `[i,j]`. Extend on position `j+1`, which is unpaired, paired to a `k < i`, or paired to a `k > j+1`. When `j = n` there is no `j+1`, so set `Zout[i,n] = Z[1,i-1]`. The deck's formula does not state this boundary.

Loop energy model (Zuker), with multiloop cost `a + b*branches + c*unpaired`:

```
F[i,j]  = min(F[i+1,j], min_{i<k<=j} C[i,k] + F[k+1,j])
C[i,j]  = min(H(i,j), min_{i<k<l<j} C[k,l] + I(i,j,k,l), min_{i<u<j} M[i+1,u] + M1[u+1,j-1] + a)
M[i,j]  = min(min_{i<=u<=j} (u-i)*c + C[u,j] + b,
              min_{i<u<=j}  M[i,u-1] + C[u,j] + b,
              M[i,j-1] + c)
M1[i,j] = min(M1[i,j-1] + c, C[i,j] + b)
```

`u` in `M` is the first base of the new branch. The deck prints the first `M` case as `min_{i<u<j} (u-i+1)c + C[u+1,j] + b`. Read literally, that drops first branches starting at `i` or `i+1`. Use the ranges above.

## Rules

| Situation                        | Rule                                                                                      | Reason                                                                     |
| -------------------------------- | ----------------------------------------------------------------------------------------- | -------------------------------------------------------------------------- |
| Empty or too-short interval      | 0 for `E` and `F`, `+inf` for `C`, `M`, `M1`, 1 for every `Z`                             | An empty interval is one structure with no energy, but it is not a branch. |
| Fill order                       | `i` from n down to 1, `j` from `i` up (or by span)                                        | Every cell reads only shorter intervals.                                   |
| Minimum hairpin length           | Set explicitly, usually 3                                                                 | The course matrix example uses 1.                                          |
| Input has T                      | Map to U before pairing                                                                   | Unmapped T never pairs and no error is raised.                             |
| GU wobble                        | Make it a parameter and record it                                                         | It changes both scores and the number of optima.                           |
| Traceback                        | Fix a tie order, compare scores before structures                                         | Pair models have many co-optima.                                           |
| Partition function on long input | Log space or scaling                                                                      | `exp(-dG/RT)` exceeds a double when `dG < -437.5 kcal/mol` at 37 C.        |
| Sum DP decomposition             | Unambiguous only                                                                          | Min ignores duplicate paths, sum counts them again.                        |
| Temperature                      | Kelvin, `R = 0.0019872 kcal/(mol K)`                                                      | 37 in place of 310.15 changes every probability by orders of magnitude.    |
| Cost                             | Nussinov and McCaskill pair model are O(n^3) time, O(n^2) space                           | Unbounded interior loops make Zuker O(n^4).                                |
| Matching RNAfold                 | Match its interior loop cap (default 30), dangling ends and parameter set (beyond course) | The deck recursion has no cap or dangles.                                  |

## Stacking table indexing

The deck table is symmetric with pair types `CG GC GU UG AU UA` but does not say how to index it. It matches the ViennaRNA convention (beyond course): row is the outer pair `(x[i], x[j])`, column is the inner pair read backwards `(x[j-1], x[i+1])`.

## Pitfalls

- **Outer boundary missing.** Detect with `p` from brute force, or a `p` of 0 for a pair that some structure contains.
- **Inner pair read forwards in the stack table.** Detect with single stacks. A whole-stem test can pass by cancellation: the two stacks of `5'GGC3'` swap values and still sum to -6.7.
- **`Z` empty interval set to 0.** `Z[1,n]` collapses.
- **Weights applied per pair but energies defined per loop.** Rescore each traceback with an independent loop decomposer and compare to the DP value.
- **Interval off by one in the hairpin test.** Test sequences where the only pair has exactly `m-1`, `m` and `m+1` unpaired bases.

## Verify on a toy case

**Nussinov matrix.** `AGGGCCCTTTAAA`, -1 per pair, `m = 1`.

| Setting                                | Optimum | Co-optimal structures |
| -------------------------------------- | ------- | --------------------- |
| Watson-Crick, T as U (the deck matrix) | -5      | 5                     |
| Watson-Crick plus GU                   | -5      | 8                     |
| Watson-Crick, `m = 3`                  | -3      | 3                     |

The Watson-Crick top row for `m = 1` is `0 0 0 0 -1 -2 -2 -3 -3 -3 -4 -4 -5`. With GU, the ninth entry is -4. If T is left unmapped with GU on, the optimum is -2. `(.((.)))((.))` must be among the optima at `m = 1`.

**Partition function.** `GGGAAACCC`, `m = 3`, weight 2 per pair, GU on. `Z = 63`. With empty `Z = 0` the result is 0. P(G2 pairs C9) is `10/63`. Without the `Zout[i,n]` boundary it comes out 0.

**Multiloop.** `GGAAACGAAACC`, `m = 3`, hairpin -1, interior and stack -1, `a = -1`, `b = c = 0`. MFE is -3, `((...)(...))`. The deck's printed `M` ranges give -2.

**One stack.** From the deck table:

| Stack (5'->3' over 3'->5') | Lookup            | Value |
| -------------------------- | ----------------- | ----- |
| GG / CC                    | row GC, column CG | -3.3  |
| GC / CG                    | row GC, column GC | -3.4  |
| CG / GC                    | row CG, column CG | -2.4  |

Reading GG / CC as column GC gives -3.4, which is wrong.

**Ambiguity.** `AAA` has one structure. A recursion that may skip either end (`S -> aS | Sa | empty`) counts `2^3 = 8`.

## Source

- Nussinov recurrence, matrix, traceback: deck "Filling the DP matrix" and "Recovering the structure by backtracking", book pp. 179-180.
- Zuker recursions and `M`, `M1`: deck "Recursions in the loop based energy model", book pp. 180-181.
- Stack table and loop sum: deck "Energy parameters example" and "Loop based energy model".
- Inside and outside: deck "Calculating the partition function" and "Outer partition function", book p. 182.
- The corrected `M` ranges, `Zout` boundary and toy numbers were checked by brute-force enumeration, not taken from the course.
