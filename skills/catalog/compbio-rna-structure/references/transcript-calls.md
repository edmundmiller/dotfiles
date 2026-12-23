# Transcript, target and translation calls

## When this matters

You are reviewing miRNA target predictions, lncRNA annotation, an inference from mRNA level to protein, or a codon usage metric.

## Decision table

| Situation                                  | Choice                                                                            | Reason                                                                    |
| ------------------------------------------ | --------------------------------------------------------------------------------- | ------------------------------------------------------------------------- |
| Animal miRNA targets                       | Seed match (miRNA bases 2-8) in 3' UTRs, then more evidence                       | Pairing is partial, so one miRNA may have hundreds of targets.            |
| Plant miRNA targets                        | Near-perfect complementarity, including coding sequence                           | Plants mostly cleave the target.                                          |
| Testing strong animal targets              | RNA-seq is a usable readout                                                       | mRNA destabilization accounts for most of the strongly repressed targets. |
| Testing translation-only effects           | Ribosome profiling or proteomics                                                  | mRNA level misses them.                                                   |
| "mRNA went up, so protein did"             | Do not accept without protein or translation data                                 | Initiation, elongation, decay and protein turnover all intervene.         |
| Ribosome profiling drug                    | Cycloheximide for elongating ribosomes, harringtonine for start sites             | They freeze different steps.                                              |
| lncRNA discovery                           | Chromatin marks, transcript structure, conservation and coding potential together | No single one is sufficient.                                              |
| Excluding coding transcripts by ORF length | Do not use length alone                                                           | Long transcripts contain long ORFs by chance.                             |
| lncRNA function                            | Treat co-expression as a hypothesis                                               | Guilt by association gives a pathway, not a mechanism.                    |
| lncRNA conservation                        | Expect between introns and protein-coding sequence                                | A coding-gene conservation filter discards real ones.                     |

## Codon bias indices

| Index                                 | Needs                                     | Watch for                                                      |
| ------------------------------------- | ----------------------------------------- | -------------------------------------------------------------- |
| Frequency of optimal codons, CBI      | Which codons are optimal                  | Often assumes tRNA gene copy tracks abundance.                 |
| CAI                                   | A reference set of highly expressed genes | Geometric mean of per-codon weights.                           |
| Effective number of codons (20 to 61) | Sequence only                             | 20 is maximal bias, 61 is equal use. It ignores the tRNA pool. |
| tRNA adaptation index                 | tRNA gene copy numbers                    | Copy number stands in for abundance.                           |

The book defines a CAI weight as codon frequency over the amino acid's total frequency. The standard definition (Sharp and Li, beyond course) divides by the most frequent synonymous codon. Check which one the code uses before comparing numbers.

## Pitfalls

- **Seed off by one.** 1-based bases 2-8 is `seq[1:8]`. The target site is its reverse complement.
- **U and T mismatch between miRNA and UTR.** Zero hits is the symptom.
- **No chance expectation for seed hits.** Compare with shuffled miRNAs or require conservation of the site.
- **One isoform's UTR used for every gene.** State the annotation and UTR choice (beyond course).
- **Codon usage differences read as selection.** GC content and strand mutation bias also shift usage.

## Verify on a toy case

Let-7a `UGAGGUAGUAGGUUGUAUAGUU`: seed `GAGGUAG`, site in the mRNA `CUACCUC` (`CTACCTC` in a DNA FASTA). With uniform random bases a given 7-mer occurs at rate `1/4^7`, so 20 million nt of UTR hold about 1,221 chance matches.

CAI: one amino acid with two codons used 80% and 20% in the reference. A gene uses each once. Book weights give `sqrt(0.8 * 0.2) = 0.40`. Sharp and Li weights give `sqrt(1.0 * 0.25) = 0.50`.

ORF by chance: in 3,000 random nt with uniform bases, one forward frame has an ORF of at least 100 codons (ATG included, stop excluded) with probability 0.088. Across three frames it is about 0.24, treating frames as independent. GC-rich sequence has fewer stops, so expect more.

## Source

- Seed, plant vs animal pairing, destabilization: book pp. 216-217.
- ORFs by chance, chromatin maps, conservation, guilt by association: book p. 208.
- mRNA as a protein proxy, ribosome profiling drugs: book pp. 191-194.
- Codon bias measures: book pp. 195-196.
- Let-7a is a standard example chosen here, not course data.
