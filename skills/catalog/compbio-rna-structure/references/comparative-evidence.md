# Comparative evidence for a structure

## When this matters

Someone claims a structure is conserved, or you are computing covariation, running consensus folding, or reviewing a figure with colored paired columns.

## What a column pair shows

| Observation                                       | Reading                              | Reason                                                      |
| ------------------------------------------------- | ------------------------------------ | ----------------------------------------------------------- |
| Compensatory changes (AU to CG), pairing kept     | Strong support                       | Two changes preserve the pair.                              |
| Consistent changes (AU to GU), one side varies    | Weak support                         | One change keeps the pair and needs no coordinated partner. |
| Invariant pair                                    | Compatible, not informative          | Sequence constraint alone explains it.                      |
| High mutual information, combinations cannot pair | Not a base pair                      | MI measures dependence, not pairing.                        |
| Many incompatible sequences                       | Evidence against, or a bad alignment | Check the alignment before the structure.                   |

```
MI(i,j) = sum over X,Y of f_ij(XY) * log2( f_ij(XY) / (f_i(X) * f_j(Y)) )
```

## Rules

- Count compensatory and consistent changes separately. MI is zero when only one column varies.
- Report MI beside the fraction of sequences that can pair.
- Compare MI to a null. Small alignments give large MI by chance. Shared ancestry also creates apparent covariation, so use a tree-aware null or model (R-scape is one, beyond course).
- Too little variation means the alignment cannot test the structure. Say so, and combine with thermodynamics.
- Consensus folding averages single-sequence energies and adds a covariance term. Compensatory changes stabilize, disrupting changes penalize.
- `SCI = consensus MFE / mean of the single-sequence MFEs`. Near 0 means no shared structure. It can exceed 1 because the consensus includes the covariance bonus.
- SCI is high for nearly identical sequences whether or not they are functional (beyond course). Report mean pairwise identity with it.
- The alignment is an input, not ground truth. An aligner that ignores structure can shift paired columns (beyond course). See [alignment](../../compbio-alignment/SKILL.md).

## Pitfalls

- **Structure predicted from the alignment, then "validated" by covariation in the same alignment.** Ask which data chose the pairs.
- **Near-identical species counted as independent support.** Detect by deduplicating or weighting by the tree and recomputing. See [phylogenetics](../../compbio-phylogenetics/SKILL.md).
- **Gaps treated as a fifth base or silently dropped.** State the rule. Recompute MI both ways on gappy columns.
- **Reverse strand alignment.** GU becomes CA, which does not pair. Check orientation before judging consistent mutations.
- **Log base unstated.** Natural log and log2 MI differ by a factor of 1.443.

## Verify on a toy case

Four sequences. Read column strings top to bottom. MI in bits.

| Column i | Column j | Pairs          | Sequences that can pair | MI  |
| -------- | -------- | -------------- | ----------------------- | --- |
| `AUGC`   | `UACG`   | AU, UA, GC, CG | 4                       | 2.0 |
| `GGGG`   | `CCCC`   | GC only        | 4                       | 0.0 |
| `GGGG`   | `CCUU`   | GC, GU         | 4                       | 0.0 |
| `GGAA`   | `CCUU`   | GC, AU         | 4                       | 1.0 |
| `ACGU`   | `ACGU`   | AA, CC, GG, UU | 0                       | 2.0 |

Null size: with 4 sequences and independent uniform bases, the expected MI of two columns is 0.83 bits, and 52% of column pairs reach at least 1 bit (exact enumeration). With 8 sequences the expectation is still about 0.77 bits (simulation).

SCI, from the deck's RNAz figure: single MFEs -9.6, -7.7, -4.9 and consensus -8.9 give `-8.9 / -7.4 = 1.20`.

## Source

- Consistent and compensatory mutations, MI: deck "Inferring structure from phylogenetic information", book p. 183.
- Consensus energy and covariance term: deck "Combining phylogenetic information and thermodynamics", book p. 183.
- SCI: deck "Structural RNA gene finder: RNAz".
- Phylo-SCFG: book p. 185.
