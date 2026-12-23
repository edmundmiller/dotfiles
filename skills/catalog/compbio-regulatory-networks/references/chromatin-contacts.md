# Chromatin contacts

## When this matters

- Reviewing or porting Hi-C matrix normalization, compartment calls or lamina domains.
- Deciding which assay can answer a 3D genome question.
- A claim that two loci "touch" or that lamina contact silences a gene.

## Assay choice

| Question                             | Assay                                     | Reason                                             |
| ------------------------------------ | ----------------------------------------- | -------------------------------------------------- |
| One locus pair                       | 3C, or ChIP-loop for a protein-bound pair | primers target both ends                           |
| One locus against the genome         | 4C                                        | one fixed viewpoint                                |
| Many loci against many               | 5C                                        | multiplexed amplification                          |
| All against all                      | Hi-C                                      | biotin marks every ligation junction               |
| All contacts mediated by one protein | ChIA-PET                                  | immunoprecipitation then ligation                  |
| Contact with the nuclear lamina      | DamID (LaminB1-Dam) or lamin ChIP         | DamID needs no antibody but needs a fusion protein |

## Analysis rules

| Situation                                   | Choice                                                                           | Reason                                                            |
| ------------------------------------------- | -------------------------------------------------------------------------------- | ----------------------------------------------------------------- |
| Biases known and measurable                 | Explicit model: fragment length, GC and mappability factors                      | each enters digestion, ligation or sequencing                     |
| Biases unknown, assume multiplicative       | Matrix balancing: O_ij = B_i B_j T_ij with each row of T summing to 1            | gives all loci equal visibility                                   |
| Far-apart restriction sites in a read pair  | Filter as non-specific ligation                                                  | they imply implausibly large fragments                            |
| Comparing contacts at different separations | Divide by the expected value at that genomic distance                            | nearby loci contact more, hence the strong diagonal               |
| Compartments                                | PCA on the normalized matrix, A is open and gene-rich, B is closed and gene-poor | reduces the matrix to a 1D track                                  |
| DamID signal                                | log2(fusion / Dam-only)                                                          | Dam-only controls for accessibility                               |
| Domains across cell types                   | HMM on the track, then separate constitutive from facultative                    | about 70% of the genome kept its class in the cell types compared |

## Pitfalls

- **Compartment sign is arbitrary.** Detect: orient each chromosome so positive means higher gene density or active marks.
- **Balancing empty or near-empty bins** diverges or amplifies noise. Detect: inspect row sums and filter before balancing.
- **Balancing assumes equal visibility.** Copy number changes and rearrangements in cancer break it, and the reference may be wrong. Detect: look for block changes in raw coverage and bright off-diagonal blocks.
- **Contact frequency read as distance.** The two are not directly related. Detect: ask for imaging or other independent support.
- **Population average read as one cell.** Contacts and DamID signal average millions of cells. Detect: check whether the claim needs single-cell data.
- **DamID read as a timed snapshot.** Methylation is irreversible and accumulates over about 24 hours, within about 1.5 kb of the fusion.
- **DamID zero is uncertain.** Detect: report relative preference unless the zero was calibrated.
- **Ligation and restriction site density** vary by enzyme. Detect: repeat with a second enzyme.
- **Lamina contact read as cause of silencing.** Domains correlate with low expression. Artificial tethering gave mixed results.

## Verify on a toy case

Raw symmetric matrix O = [[4,2],[2,1]]:

- Factors B = (sqrt(8), sqrt(2)) give T = [[0.5,0.5],[0.5,0.5]].
- Each row of T sums to 1. The 4-fold difference in self-contacts was all bias.

Distance correction: raw counts 10, 10, 40 on one off-diagonal have mean 20, so observed/expected is 0.5, 0.5, 2.

## Source

Book ch. 22: lamina domains pp. 349-351, 5C-family assays pp. 352-353, DamID interpretation p. 355, Hi-C matrix and compartments p. 356, bias sources and correction p. 357, 5D modeling pp. 358-360, tethering experiments p. 362.
