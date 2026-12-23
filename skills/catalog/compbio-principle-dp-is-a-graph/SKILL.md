---
name: compbio-principle-dp-is-a-graph
description: "Apply when writing, porting or debugging a dynamic program (alignment, Viterbi, forward, Nussinov, tree DP): draw it as a path problem on a DAG and pin down cells, edges, borders and traceback before coding."
disable-model-invocation: true
---

# Every DP is a path through a graph

A dynamic program is a best-path or sum-over-paths problem on a directed acyclic graph. Cells are nodes. Recurrence terms are edges with weights. Borders are the source edges. Alignment, Viterbi, forward, Nussinov folding and Sankoff parsimony all fit this shape.

Before writing or diffing a DP, state four things:

1. **Nodes.** What one cell means, in words: "best score of aligning a[0..i) with b[0..j)". Half-open or closed indices, and whether index 0 is the empty prefix.
2. **Edges.** Every predecessor of a cell and the weight of each edge. Affine gaps need three node layers (match, gap in a, gap in b), not one.
3. **Sources and sinks.** Border initialization and where the answer is read. This is what separates global, local, semi-global and overlap alignment. Global: borders i·g, read the corner. Local: floor every cell at 0, read the max cell. End-gap-free: borders 0, read the max of the last row or column.
4. **Semiring.** Max-plus for Viterbi and alignment. Sum-product (log-sum-exp in log space) for forward and backward. Porting a Viterbi into a forward means swapping the semiring and nothing else.

Ties in traceback are a choice, not an accident. Name the tie-break order (diagonal, up, left) when matching another tool's output.

## Verify on a toy case

Global alignment of AGT with GT. Match +1, mismatch -1, linear gap -1.

- Correct borders (0, -1, -2, -3) give score 1 (A aligned to a gap, then GT to GT).
- Borders left at 0 give score 2. That is the end-gap-free score, so a global aligner returning 2 has a border bug.
- Local (Smith-Waterman) gives 2 for GT with GT.

When a port disagrees with the reference by exactly one end-gap penalty, check the borders first.

## Related

- [compbio-alignment](../compbio-alignment/SKILL.md), [compbio-hmm](../compbio-hmm/SKILL.md), [compbio-rna-structure](../compbio-rna-structure/SKILL.md), [compbio-phylogenetics](../compbio-phylogenetics/SKILL.md)

## Sources

Lecture 2 (2010 slides "Dynamic Programming", scribe notes Lecture_2_AB_WB). Book ch. 2, pp. 31-37 (optimal substructure, memoization vs bottom-up, Needleman-Wunsch traceback) and p. 43 (NW summary).
