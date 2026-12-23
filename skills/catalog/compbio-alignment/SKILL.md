---
name: compbio-alignment
description: Reviews sequence alignment and string matching decisions. Use when porting or debugging an aligner, scores or CIGARs disagree with a reference tool, choosing global or local mode, gap penalties or matrices, tuning BLAST-like seeds or bands, or reviewing k-mer, suffix array or BWT code.
---

# Sequence alignment

This lens settles which alignment problem the code solves, what its score means,
and whether the implementation can return something other than the optimum.

## Write down the model first

Before you code or judge, write these five lines.

1. **Inputs.** Which sequence is the query, its alphabet, and which strands are searched.
2. **Mode.** Which ends of each sequence may stay unaligned at no cost.
3. **Score.** The substitution score `s(a,b)` and the cost `w(k)` of a gap of length `k`.
4. **Recurrence.** `F(i,j)` scores prefixes `S[1..i]` and `T[1..j]` in an `(m+1) x (n+1)` table.
   `F(i,j) = max(F(i-1,j-1)+s(S_i,T_j), F(i-1,j)-d, F(i,j-1)-d)` for linear gap cost `d`.
5. **Guarantee.** Exact or heuristic, and the rule that breaks ties.

If any line is unknown, read it from the reference tool's source or output on a
toy input. Do not guess from the option name.

## Route by question

Read the guide for the question that could change the answer.

- Do two aligners disagree, or is the mode, gap model, initialization or traceback in doubt? [Recurrence and traceback](references/recurrence.md)
- What do the matrix, penalties or score mean, and are they right for these sequences? [Scores and parameters](references/scores.md)
- Can a seed, band, filter or progressive step miss the real answer? [Heuristics](references/heuristics.md)
- Do you need less time or memory without changing output, or are you reviewing a hash or index? [Exact speedups](references/exact-speedups.md)

Sibling lenses cover the general ideas: [DP is a graph](../compbio-principle-dp-is-a-graph/SKILL.md),
[log-odds scores](../compbio-principle-log-odds-scores/SKILL.md),
[null model](../compbio-principle-null-model/SKILL.md),
[HMMs](../compbio-hmm/SKILL.md) for probabilistic alignment and profiles, and
[phylogenetics](../compbio-phylogenetics/SKILL.md) for guide trees and orthology.

## Non-negotiable checks

- **Boundaries.** Print the first row, first column and end cells on a toy pair. They match the stated mode.
- **Rescore.** Sum `s` and gap costs over the emitted alignment. It equals the reported score, and the non-gap characters spell the claimed input substrings.
- **Brute force.** On random pairs of length 6 or less, enumerate every alignment. The best one equals the DP score.
- **Gap convention.** Align a toy pair that forces a gap of length 3. The charged cost matches `w(3)` as you wrote it.
- **Port parity.** Compare coordinates and CIGAR, not only score, on homopolymers and tandem repeats. Ties show up there.
- **Heuristic recall.** Run exact DP on a sample of the same inputs. Report the fraction of its hits the heuristic recovers.

## Sources

MIT 6.047/6.878, 2010: lecture 2 slides `Lecture02_-_Dynamic_Programming` and
scribe notes `Lecture_2_AB_WB`; lecture 3 slides `Lecture03_-_Sequence_alignmentII`
and scribe notes `2010_lec3`; lecture 4 slides `Lecture04_StringMatching`.
Compiled 2015 notes: chapter 2, pp. 25-44, and chapter 3, pp. 45-62. Page numbers
are the printed page footers, which run 2 ahead of the table of contents.
