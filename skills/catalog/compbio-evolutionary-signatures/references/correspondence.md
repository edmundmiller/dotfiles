# Assembly, alignment and orthology

## When this matters

- Porting or reviewing an assembler or whole-genome aligner, or choosing between global and glocal alignment.
- Judging whether an assembly is good enough to compare.
- Mapping genes or regions between species before any signature is scored.
- Reviewing a pipeline that uses best reciprocal hits.
- A conserved gene suddenly looks fast-evolving, lost or noncoding in one species.
- The clade has duplications, polyploidy or large gene families.

## Rules

Check the three layers in order. An error in one looks like biology in the next.

### Assembly

| Symptom or situation                                                             | Choice                                                             | Reason                                                 |
| -------------------------------------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------ |
| Contig with much higher depth, or several unique contigs joining it at one point | Treat as a collapsed repeat                                        | Reads from all copies piled onto one                   |
| Repeats longer than reads                                                        | Use read pairs or longer reads to bridge them                      | The overlap graph alone cannot order them              |
| Short reads at large scale                                                       | String or de Bruijn graph, with edge copy numbers solved as a flow | All-against-all overlap does not resolve the junctions |
| Read joining two distant places                                                  | Treat as chimeric when its edge carries little flow                | It is an artifact, not a rearrangement                 |
| Heterozygous diploid sample                                                      | Expect two alleles and do not force one consensus silently         | Allele differences look like errors                    |
| High or low GC and low-complexity sequence                                       | Check coverage there before calling anything absent                | Short reads struggle with these                        |

Current long-read assemblers and tools such as QUAST and BUSCO measure these problems (beyond course).

### Whole-genome alignment

| Situation                                  | Choice                                                                      | Reason                                       |
| ------------------------------------------ | --------------------------------------------------------------------------- | -------------------------------------------- |
| Short, collinear sequences                 | Full dynamic programming                                                    | Exact, but cost grows as n^k for k sequences |
| Long, collinear regions                    | Find local hits, chain them, run restricted DP between them (LAGAN)         | Full DP is too slow                          |
| Inversions, translocations or duplications | Glocal: build a homology map first (Shuffle-LAGAN)                          | A global chain cannot represent them         |
| Many species                               | Progressive alignment along a guide tree, closest pairs first (Multi-LAGAN) | Full DP in k dimensions is not feasible      |

Kernels and recurrences belong to [compbio-alignment](../../compbio-alignment/SKILL.md). Progressive Cactus and minimap2 are current choices (beyond course).

### Genes and regions

Represent correspondence as a weighted bipartite graph. Nodes are genes with coordinates. Edges are protein similarity. Orthologs are one-to-one matches. Paralogs give one-to-many or many-to-many.

**Best unambiguous subgroups (BUS).** Keep an edge when its weight is at least T times the best weight of either endpoint. Treat each connected group of kept edges as one subgroup. Repeat inside subgroups with a higher T. Prefer edges inside blocks of conserved gene order.

| Situation                                       | Choice                                                                                      | Reason                                                  |
| ----------------------------------------------- | ------------------------------------------------------------------------------------------- | ------------------------------------------------------- |
| Clear single best match inside a syntenic block | One-to-one ortholog                                                                         | Sequence and position agree                             |
| Near-tied candidates                            | Keep the group many-to-many until gene order decides                                        | A best hit hides the tie                                |
| Suspected genome duplication                    | Map two regions to one outgroup region                                                      | Sister regions interleave the outgroup's genes          |
| Paralogs closer to each other than to orthologs | Trust gene order, and suspect gene conversion                                               | Conversion overwrites the history that similarity reads |
| Telomeric or expanded families                  | Exclude or flag from one-to-one analyses                                                    | Most ambiguity sits there                               |
| Gene versus species history matters             | Gene tree reconciliation, see [compbio-phylogenetics](../../compbio-phylogenetics/SKILL.md) | Pairwise hits cannot date a duplication                 |

OrthoFinder is a common current choice for orthogroups (beyond course).

In yeast, over 90% of genes resolved one-to-one. 80% of ambiguities fell in 5% of the genome, at 31 of 32 telomeres. After the yeast genome duplication, most genes returned to one copy. Of 457 retained pairs, 13% showed gene conversion, and in 95% of accelerated cases only one copy sped up.

## Pitfalls

- **Collapsed repeat read as one gene.** Paralog differences appear as variants or fast evolution. Detect it from depth and from reads that disagree at the same columns together.
- **N50 compared across different contig cutoffs.** Detect it with the toy case below. Fix the cutoff and total length first, and report correctness separately, since N50 measures only contiguity.
- **Rearrangement forced into a global alignment.** An inverted exon appears deleted. Detect it by checking known exons for alignment coverage in each species.
- **Best reciprocal hit treated as orthology.** It returns an answer even on a one-point margin. Detect it by recording the second-best score ratio for every pair.
- **One-to-one forced after genome duplication.** One copy is discarded, or the fast copy is paired wrongly. Detect it from depth, where one outgroup block is covered by two query blocks with interleaved genes.
- **Hidden paralogy after differential loss.** Each species keeps a different copy, which looks like a one-to-one pair. Detect it from flanking gene order.
- **Absence called loss.** An assembly gap or missed annotation looks the same. Detect it by searching the DNA in the syntenic interval.
- **Ties broken by input order.** Output changes when genes are reordered. Detect it by shuffling the input and diffing.

## Verify on a toy case

**N50.** Contigs of 100, 80, 50, 30, 20, 10 and 10 kb total 300 kb. N50 is 80. Adding forty 5 kb contigs raises the total to 500 kb, and N50 drops to 30 with no change to the large contigs.

**Ortholog groups.** Similarity edges: a1-b1 90, a1-b2 88, a2-b1 87, a2-b2 89, a3-b3 95, a3-b1 30.

| Method              | Result                        |
| ------------------- | ----------------------------- |
| Best reciprocal hit | a1-b1, a2-b2, a3-b3           |
| BUS, T = 0.3        | one group of all six genes    |
| BUS, T = 0.9        | {a1, a2, b1, b2} and {a3, b3} |
| BUS, T = 0.98       | {a1, a2, b1, b2} and {a3, b3} |
| BUS, T = 0.99       | a1-b1, a2-b2, a3-b3           |

a3-b3 is safe. The other two pairs rest on a margin of about 1%. Report them as ambiguous unless gene order supports the split.

The either-endpoint rule is an implementation choice made here. The slides show the threshold and connected components but not this detail. Check it against the tool you port.

## Source

- Assembly: book 5.2 and 5.3, pages 93-102; Lecture05 slides "Genome assembly, alignment and duplication", including "String graph concept".
- Whole-genome alignment: book 5.4, pages 102-105; same deck, "LAGAN", "MLAGAN" and "S-LAGAN" slides.
- BUS and synteny: Lecture05 III slides "Best unambiguous subgroups" and "Conservation of gene order"; book 5.5, pages 105-107; scribeNotesL05 page L05-20.
- Ambiguity at telomeres: Lecture05 III slide "Identify regions of rapid change"; book 5.6, page 107.
- Genome duplication, retained pairs, gene conversion: Lecture05 III slides "Gene interleaving", "Fate of duplicated genes", "Scenarios for rapid gene evolution" and "Evidence of gene conversion"; book 5.7, pages 109-110.
