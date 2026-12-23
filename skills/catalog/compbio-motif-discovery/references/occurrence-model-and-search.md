# Model and search

## When this matters

- Choosing a tool or mode for a set of promoters, peaks or peptides.
- Reviewing an analysis that reports "the motif" for a gene set.
- A motif appears in every sequence, including ones that should lack it.
- Deciding whether one run of one search is enough.

## Decisions

### Occurrence model

| Situation                                                                   | Choice                                 | Reason                                                                  |
| --------------------------------------------------------------------------- | -------------------------------------- | ----------------------------------------------------------------------- |
| Every sequence is known to carry one site                                   | OOPS                                   | It forces `sum_j Z_ij = 1` for each sequence.                           |
| Gene set from clustering or a noisy assay, so some sequences lack the motif | ZOOPS                                  | It can put probability on "no site" instead of inventing one.           |
| Sites may repeat within a sequence                                          | TCM                                    | It treats every width-`W` window independently and allows any number.   |
| Peptides known to bind one MHC II allele, 9 to 30 residues, one shared core | One site per peptide, with alphabet 20 | The lecture used Gibbs sampling to find a length-9 core in 462 binders. |

TCM ignores which sequence a window came from and that neighbouring windows overlap. Enforce non-overlap when you report sites.

### Search method

| Situation                                                               | Choice                                      | Reason                                                                 |
| ----------------------------------------------------------------------- | ------------------------------------------- | ---------------------------------------------------------------------- |
| Need a deterministic, repeatable result                                 | EM from several starts                      | EM climbs to a local maximum set by its start.                         |
| EM starts keep landing on different motifs                              | Gibbs sampling with several initializations | It samples a start, so it can move downhill and leave a local maximum. |
| Some input sequences likely lack the motif                              | ZOOPS or TCM, not basic one-site Gibbs      | Basic Gibbs depends more on all sequences showing the motif.           |
| Tempted to take the best start each round (greedy)                      | Avoid it                                    | It discards all other weight when `Z` is flat.                         |
| Several genomes are aligned and you want all motifs, not one gene set's | Conservation-based enumeration              | It needs no co-regulated set but cannot name the factor.               |

Gibbs is not guaranteed to reach the global maximum. Run it several times and report the motifs that recur.

### Starts, width and extra motifs

| Situation                          | Choice                                                                                                                                       | Reason                                                             |
| ---------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ |
| Choosing EM starts                 | MEME seeding: one start per distinct length-`W` subsequence, run one EM iteration each, keep the highest likelihood, then run to convergence | The starts come from the data, so a real site seeds its own motif. |
| Building a matrix from a seed word | Give the seed letter `x` and each other letter `(1 - x) / (M - 1)`, with `M` the alphabet size                                               | A zero entry would block every other letter.                       |
| A second motif is wanted           | Multiply the prior on each start by the probability that the window overlaps no earlier site                                                 | Otherwise the search finds the first motif again.                  |
| `W` is unknown                     | Run a range of widths (beyond course)                                                                                                        | The course model fixes `W`. TF motifs are typically 6 to 8 bp.     |
| Known gapped structure             | Seed with two short words and a gap, then extend                                                                                             | The course's conservation search starts from 3-gap-3 seeds.        |

Current tools such as MEME Suite and HOMER offer these choices as options or separate programs (beyond course). Read their documentation for the exact objective before assuming it matches the table above.

## Pitfalls

- OOPS on a mixed set. The non-members get a confident-looking site each. Detect it by rerunning as ZOOPS and listing sequences whose total `Z` drops below 0.5.
- Position independence. A real dependency between neighbouring bases is invisible to the matrix. Detect it by comparing observed dinucleotide counts in the called sites with the product of the column frequencies.
- Fixed spacing. A factor pair with variable spacing gives a weak or half motif. Detect it by checking for a second enriched word at varying offsets.
- One motif per run. A dominant repeat or a strong motif hides weaker ones. Detect it by masking the first motif's sites and rerunning.
- One strand. The lecture's equations scan one strand. A TF search should cover both (beyond course: add the reverse-strand windows as extra candidates in the same normalization). miRNA targets are strand-specific, so scan only the transcribed strand.

## Verify on a toy case

`W = 3`, uniform background, and this matrix:

| base | k=1 | k=2 | k=3 |
| ---- | --- | --- | --- |
| A    | .1  | .5  | .2  |
| C    | .4  | .2  | .1  |
| G    | .3  | .1  | .6  |
| T    | .2  | .2  | .1  |

Sequence 1 is `GCTGTAG` and sequence 2 is `TTTTTTT`. Each has 5 starts. Set `gamma = 0.5`, so `lambda = 0.1`.

| Quantity                                          | `GCTGTAG` | `TTTTTTT`                  |
| ------------------------------------------------- | --------- | -------------------------- |
| Sum of window odds                                | 8.192     | 1.280                      |
| OOPS total `Z`                                    | 1         | 1, with 0.2 at every start |
| ZOOPS total `Z`, the probability of having a site | 0.621     | 0.204                      |

The ZOOPS update is `gamma = (0.621 + 0.204) / 2 = 0.412`, so the new `lambda` is 0.0825. Under TCM with `lambda = 0.1`, the expected number of sites in `GCTGTAG` is 0.687 and the last window (`TAG`) has `Z = 0.299`.

## Sources

- OOPS, ZOOPS, TCM and their E and M steps: Lecture 11 slides 6-7; scribe notes pp. 8-10; book pp. 262-264.
- EM, Gibbs and greedy, local maxima, multiple starts: slides 4-5 and 9-10; scribe notes pp. 7-8; book pp. 259-262.
- Gibbs "more dependent on all sequences to exhibit the motif": slides 10.
- MEME seeding and seed matrix: slides 8. Overlap prior: slides 8 and book p. 264.
- MHC II Gibbs example: slides 15.
- Conservation seeds and 3-gap-3: book pp. 260-261 and 268-269. For that approach use [evolutionary signatures](../../compbio-evolutionary-signatures/SKILL.md).
- The book says TCM allows "zero, one, or even two" sites (p. 264). Its own definition on p. 262 is zero or more.
