# Exact speedups

## When this matters

- DP runs out of memory.
- Porting or reviewing rolling hashes, k-mer lookup, Z or KMP code, suffix arrays or an FM-index.
- A change claims to be faster with identical output.

## Rules

| Need                                              | Choice                                               | Reason                                                                    |
| ------------------------------------------------- | ---------------------------------------------------- | ------------------------------------------------------------------------- |
| Alignment score only                              | Keep the previous and current row or column          | Each cell reads three neighbors, so memory is linear                      |
| Score and path in linear memory                   | Divide and conquer at the middle column (Hirschberg) | Forward plus reverse scores locate the crossing, total work at most `2mn` |
| The same with affine gaps (beyond course)         | Myers-Miller                                         | The crossing can fall inside a gap                                        |
| One exact pattern in one text                     | Z, KMP or Boyer-Moore                                | Linear in pattern plus text, worst case                                   |
| Many k-length lookups or a cheap streaming filter | Karp-Rabin rolling hash                              | Each window updates in constant time                                      |
| Many queries against one text                     | Suffix tree                                          | Query time follows pattern length, memory is large                        |
| The same with less memory                         | Suffix array                                         | Binary search over sorted suffixes                                        |
| Short reads against a large genome                | BWT or FM-index                                      | Stored size stays near the text size                                      |

A speedup in this list is exact. Require byte-identical output on a fixture
before and after.

## Pitfalls

| Failure                                                                | How to detect it                                                                                      |
| ---------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| Hash match reported without comparing the strings                      | Use a tiny modulus in a test. Spurious hits must be rejected                                          |
| `%` returns a negative remainder in C, Rust and Java                   | Toy 1 gives -5 instead of 8                                                                           |
| Fixed modulus collides on structured input                             | Feed periodic and homopolymer input. Count verifications                                              |
| Split score sums two affine alignments and opens one gap twice         | Toy 3 gives -1 instead of 1                                                                           |
| Reverse pass does not reverse both sequences, or uses other boundaries | The maximum of forward plus reverse must equal the full DP score                                      |
| Z-box end is exclusive but tested as if inclusive                      | Fix one convention. With `r = l + Z_l` a position is inside only if `k < r`. The slides test `k <= r` |
| Suffix structure built without a terminal symbol                       | A suffix that is a prefix of another disappears. Test on `aaaa`                                       |
| Two-bit packing has no code for `N` (beyond course)                    | Put `N` inside a k-mer in the fixture                                                                 |

## Verify on a toy case

### Toy 1: rolling hash

`T = 2359023141526739921`, `P = 31415`, modulus 13.

- Pattern hash is **7**.
- Windows starting at positions 7 (`31415`) and 13 (`67399`) both hash to 7. The first is real, the second is spurious.
- Roll from `31415` to `14152`: `(7 - 3*3)*10 + 2 = -18`. Mathematical mod 13 gives **8**. Truncated remainder gives **-5**. Here `3 = 10000 mod 13`.

### Toy 2: Z values

For `S = aabcaabxaaa`, positions 2 to 11 are `1 0 0 3 1 0 0 2 2 1`. One slide
shows a final 0, which is wrong. For `aaaa`, positions 2 to 4 are `3 2 1`.

### Toy 3: middle split

Linear gaps, `S = AGT`, `T = AAGC`, match +1, mismatch -1, gap 2. Split `T`
after `AA` and let `i = 0..3` be the characters of `S` used on the left.

| i       | 0   | 1   | 2   | 3   |
| ------- | --- | --- | --- | --- |
| Forward | -4  | -1  | 0   | -2  |
| Reverse | -2  | 0   | -3  | -4  |
| Sum     | -6  | -1  | -3  | -6  |

The crossing is at `i = 1` and the sum **-1** equals the global score.

Affine trap: `S = ACGACG`, `T = ACGTTTACG`, `w(k) = 2 + k`. The exact score is
**1**. Split `T` after `ACGT`, inside the gap, and add two independent affine
scores over every `i`. The best sum is **-1**, short by one gap-open penalty.

## Source

- Linear space and divide and conquer: lecture 2 slides "Linear space alignment"; book pp. 38-40 and pp. 49-50.
- Karp-Rabin, rolling update, modulus, verification: lecture 4 slides; `2010_lec3` section 2; book pp. 51-54.
- Z algorithm, KMP, Boyer-Moore, suffix trees and the terminal symbol: lecture 4 slides.
- Suffix arrays and BWT: book pp. 56-57.
- Z and string matching in the compiled notes: book pp. 57-58.
