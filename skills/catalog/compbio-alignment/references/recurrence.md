# Recurrence and traceback

## When this matters

- Porting an aligner and matching its output.
- A score, coordinate or CIGAR differs from a reference tool.
- Choosing global, local or overlap mode.
- Reviewing hand-written DP.

## Rules

### Mode

`S` indexes rows with `i = 0..m`. `T` indexes columns with `j = 0..n`.

| Situation                                                 | Choice                    | First row and column                                    | End cell                             | Traceback stops at  | Reason                                                   |
| --------------------------------------------------------- | ------------------------- | ------------------------------------------------------- | ------------------------------------ | ------------------- | -------------------------------------------------------- |
| Both sequences are homologous end to end                  | Global (Needleman-Wunsch) | `F(i,0) = -i*d`, `F(0,j) = -j*d`                        | `(m,n)`                              | `(0,0)`             | Every character is charged                               |
| Only a domain or segment is shared, or bounds are unknown | Local (Smith-Waterman)    | 0                                                       | Best cell anywhere                   | First 0             | The recurrence also takes 0, so bad prefixes are dropped |
| Ends should overlap, or one may hang off the other        | Semi-global               | 0                                                       | Best of last row and last column     | First row or column | End gaps are free, internal gaps are not                 |
| Whole query inside a longer target (beyond course)        | Fit, or glocal            | 0 along the target axis, gap costs along the query axis | Best cell where the query is used up | Target axis         | Only target ends are free                                |

Do not trust the name "semi-global". The 2015 notes define it with the same words
as local alignment (p. 47). Read the initialization and end cells instead.

### Gap model

| Situation                             | Choice                          | Cost of the DP        | Reason                                  |
| ------------------------------------- | ------------------------------- | --------------------- | --------------------------------------- |
| Each gap base is an independent event | Linear, `w(k) = k*d`            | `O(mn)`               | One table is enough                     |
| One indel often spans several bases   | Affine, `w(k) = p + q*k`        | `O(mn)`, extra tables | The state records whether a gap is open |
| Coding DNA, where frame matters       | Cheaper gaps with `k mod 3 = 0` | `O(mn)`, more states  | The state tracks gap length mod 3       |
| Arbitrary `w(k)`                      | Maximize over every gap length  | `O(mn(m+n))`          | Each cell scans its row and column      |

The course names the extra affine table but does not write it out. The usual form
(beyond course) has three states, with `w(k) = p + q*k`:

```
M(i,j) = max(M, X, Y)(i-1,j-1) + s(S_i,T_j)
X(i,j) = max(M(i-1,j)-p-q, X(i-1,j)-q, Y(i-1,j)-p-q)    # S_i against a gap
Y(i,j) = max(M(i,j-1)-p-q, Y(i,j-1)-q, X(i,j-1)-p-q)    # T_j against a gap
```

Some tools omit the `X` to `Y` transitions. Check which, because it changes output.

### Which side has the gap

- The step `(i-1,j)` to `(i,j)` consumes `S_i` and puts a gap in `T`.
- The step `(i,j-1)` to `(i,j)` consumes `T_j` and puts a gap in `S`.
- With `S` as query and `T` as reference, these are CIGAR `I` and `D` (beyond course).

Both sets of scribe notes label these two terms the wrong way round (2015 p. 36).
Derive the label from the indices.

## Pitfalls

| Failure                                                                                                       | How to detect it                                                           |
| ------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------- |
| Global DP with a zeroed first row and column gives free leading gaps                                          | Toy 1 returns 1 instead of -1                                              |
| Affine boundary cells set to 0 instead of minus infinity give free gaps                                       | Align `AAAA` to the empty string. Expect `-(p+4q)`                         |
| Gap convention differs. BLAST charges `open + k*extend`, EMBOSS charges `open + (k-1)*extend` (beyond course) | Toy 2 gives 1 or 2                                                         |
| Traceback priority differs, so co-optimal paths differ                                                        | Toy 1 gives `-AGT` or `A-GT`                                               |
| Local mode has several best cells and the port picks another                                                  | Align a query that occurs twice in the target. Compare coordinates         |
| Float scores such as -0.5 make an equality test in traceback fail                                             | Store pointers during fill, or scale all scores to integers                |
| A greedy walk replaces the table                                                                              | Compare with brute force. Local best choices need not give the global best |
| Lowercase soft masks, `N`, IUPAC codes or reverse strand handled differently (beyond course)                  | Add one record of each to the parity fixture                               |
| 8-bit or 16-bit SIMD score saturates (beyond course)                                                          | Align a long identical pair whose score exceeds 32767                      |

## Verify on a toy case

### Toy 1: three modes

`S = AGT`, `T = AAGC`, match +1, mismatch -1, gap `d = 2`.

Global table:

```
        -    A    A    G    C
   -    0   -2   -4   -6   -8
   A   -2    1   -1   -3   -5
   G   -4   -1    0    0   -2
   T   -6   -3   -2   -1   -1
```

- Global score is **-1**. There are 129 possible alignments and exactly 2 reach -1: `-AGT/AAGC` and `A-GT/AAGC`.
- Priority diagonal, up, left gives `-AGT`. Priority left, up, diagonal gives `A-GT`.
- Local score is **2**, `AG/AG`, ending at cell `(2,3)`.
- Semi-global score is **1**, ending at cell `(3,4)`, with `AGT` against `AGC` and one free leading `A` in `T`.

### Toy 2: affine gap convention

`S = ACGTTTACG`, `T = ACGACG`, match +1, mismatch -1. The best alignment has
6 matches and one gap of length 3.

| Gap model                                   | Cost of the gap | Score |
| ------------------------------------------- | --------------- | ----- |
| `p + q*k`, `p=2`, `q=1`                     | 5               | 1     |
| `open + (k-1)*extend`, `open=2`, `extend=1` | 4               | 2     |
| Linear `d=1`                                | 3               | 3     |
| Linear `d=2`                                | 6               | 0     |

## Source

- Mode table: lecture 3 slides "Global vs. Local alignment"; `2010_lec3` section 1; book pp. 47-49.
- NW initialization, recurrence, traversal order: lecture 2 slides; book p. 36.
- Gap models and `w(k)`: book pp. 30-31 and p. 51; lecture 3 slides "varying gap penalties".
- `O(mn(m+n))` for general gaps: book p. 36.
- Greedy versus DP: book p. 42.
- Toy 1 matrix: lecture 2 slides, scoring matrix walkthrough.
