# Gene trees and species trees

## When this matters

Calling orthologs and paralogs, counting duplications and losses, reviewing a phylogenomic pipeline, building a species tree from many genes, or explaining conflicting topologies.

## Rules

Orthologs have a speciation node as their most recent common ancestor. Paralogs have a duplication node there. Similarity alone does not decide which.

The course pipeline is: compare proteins (BLAST), cluster into families, align, build gene trees, reconcile each with the species tree.

Maximum parsimony reconciliation (MPR) takes a rooted binary gene tree and a rooted species tree:

```
R(gene leaf) = its species
R(v)         = MRCA(R(left), R(right))      # in the species tree
v is a duplication if R(v) == R(left) or R(v) == R(right), else a speciation
```

Losses on the edge from v to child c (formula beyond course, the course marks a loss as a gap in the mapping): `depth(R(c)) - depth(R(v)) - 1` below a speciation, and `depth(R(c)) - depth(R(v))` below a duplication.

| Question or symptom                                       | Choice                                                             | Reason                                                    |
| --------------------------------------------------------- | ------------------------------------------------------------------ | --------------------------------------------------------- |
| Many losses plus one duplication around one odd placement | Suspect the gene tree and its root first                           | One misplaced branch can create them                      |
| Single short gene, very fast or very slow evolving        | Treat the topology as weak                                         | Too few informative characters                            |
| Species tree is well established                          | Use it to constrain or score gene trees                            | SPIDIR combines sequence, rate and duplication/loss terms |
| Ortholog calls need independent checking                  | Use conserved gene order (synteny)                                 | Syntenic blocks carry more information than one gene      |
| Species tree from many genes that share history           | Concatenate (supermatrix)                                          | More characters reduce sampling noise                     |
| Gene histories differ                                     | Consensus or supertree of gene trees, or a multispecies coalescent | Concatenation assumes one history                         |
| Genes differ by duplication and loss                      | Pick the species tree that implies the fewest events               | Wrong species trees imply extra events                    |
| Recombination inside the alignment                        | Do not fit one tree to the whole region                            | Different loci have different trees                       |

SPIDIR is a maximum a posteriori method. It factors the problem as sequence likelihood `P(D | T, L)`, branch lengths from gene-specific and species-specific rates, and topology from a birth-death duplication/loss model. Borrow the factoring when a single alignment is too weak. See [compbio-principle-generative-model-first](../../compbio-principle-generative-model-first/SKILL.md).

### Why a correct gene tree can disagree with the species tree

- Duplication and loss. Hidden paralogs look like orthologs after reciprocal losses.
- Horizontal gene transfer or gene conversion. A duplication followed by a speciation can look like transfer.
- Incomplete lineage sorting (ILS). Two lineages fail to coalesce in a short internal species branch. Common when the branch is short in generations relative to population size. Coalescent details are in [compbio-population-genetics](../../compbio-population-genetics/SKILL.md).

For three species, `P(discordant) = 2/3 * (1 - 1/(2N))^t`, where N is the diploid effective size and t is the internal branch in generations (unconditional form derived from the coalescent in the book). The book's "2/3 chance" applies only after the lineages have already failed to coalesce.

## Pitfalls

- Duplication rule. One line in `lecture16_scribe_notes` says duplications map to the same node "as both of its children". The rule is either child. Detect with toy 1.
- Unrooted input. NJ and reversible-model likelihood do not supply a root, and the root changes the event counts (toy 2). State the rooting method, for example an outgroup (beyond course).
- Leaf species labels. A gene assigned to the wrong species, or contamination, produces confident false events. Check the leaf to species map before reconciling.
- Gene loss versus missing annotation. An absent gene can be an assembly or annotation gap. Confirm in the genome before calling a loss (beyond course).
- MPR finds the fewest events for the tree it is given. It does not test whether the tree is right, and it has no transfer or ILS events, so both appear as duplications and losses.
- Discordance is not automatically an error. Under ILS alone the two discordant topologies are expected equally often, so a strong asymmetry points to transfer, introgression or bias (beyond course).

## Verify on a toy case

Species tree `(((mouse,rat),human),dog)`.

**1. A misplaced branch.**

| Gene tree                                   | Duplications | Losses |
| ------------------------------------------- | ------------ | ------ |
| `(((m1,r1),h1),d1)` (matches species tree)  | 0            | 0      |
| `(((m1,r1),d1),h1)` (human and dog swapped) | 1            | 3      |

In the swapped tree the root maps to the species root, as does only one of its children. A "both children" rule reports 0 duplications.

**2. Rooting.** Take the unrooted quartet that splits m1,r1 from h1,d1. Rooting on the dog branch gives 0 duplications and 0 losses. Rooting on the internal branch gives `((m1,r1),(h1,d1))`, with 1 duplication and 3 losses.

**3. Lineage sorting.** N = 10,000 and t = 20,000 generations: the chance of no coalescence on the internal branch is 0.3679, so 0.245 of independent gene trees are expected to disagree with the species tree.

## Source

- Homology definitions: `lecture15_scribe_notes`, book p. 402.
- Pipeline, reconciliation and MPR: `lecture16_scribe_notes`, book pp. 425-429.
- Species tree methods and rate decomposition: book pp. 430-432.
- Coalescent, multispecies coalescent and ILS: `lecture16_scribe_notes`, book pp. 434-436.
- SPIDIR, gene tree accuracy and synteny: `lecture16_scribe_notes`, book pp. 437-438.
- Transfer, hidden loss and concatenation: `lecture15_scribe_notes`, book p. 421. Recombination: book p. 439.
