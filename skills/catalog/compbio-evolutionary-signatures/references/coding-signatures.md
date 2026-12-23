# Coding signatures

## When this matters

- Calling an ORF, exon or extension coding or noncoding.
- Porting or reviewing a reading-frame conservation (RFC) or codon substitution frequency (CSF) scorer.
- Two tools disagree on a short ORF.

## Rules

| Situation                           | Choice                                                                     | Reason                                                         |
| ----------------------------------- | -------------------------------------------------------------------------- | -------------------------------------------------------------- |
| Long ORF, closely related species   | RFC is a usable filter                                                     | Frameshifts were 0.14% in yeast genes against 10.2% intergenic |
| Short exon or small ORF             | Use a codon model (CSF), alone or inside a segmentation model              | Indels are too rare by chance to carry signal                  |
| Possible sequencing errors          | RFC in local windows                                                       | One false indel shifts the rest of the region                  |
| New clade or different genetic code | Retrain both codon models on that clade                                    | The coding matrix learns the code from data                    |
| Rejecting an annotated gene         | Require failure with adequate species and length, then check other classes | Power depends on species choice and length                     |

**RFC.** For each informative species, compare frame positions over aligned base pairs. Try all three offsets and keep the best fraction. The species votes coding when that fraction passes a cutoff. Sum the votes.

**CSF.** Fit a 64x64 codon rate matrix on known coding alignments and another on noncoding ones. For each, the probability of child codon a from parent b over branch length t is the (a,b) entry of exp(Qt). Sum over unknown ancestors on the tree with Felsenstein's algorithm. Score each codon column independently and add the log ratios. Report decibans (10 log10) or bits. PhyloCSF is the current implementation of this idea (beyond course).

## Pitfalls

- **Denominator and gap rules differ between implementations.** The course fixes the three offsets, not what counts in the denominator. When porting, diff per-species fractions on the toy below before comparing totals.
- **Missing species votes noncoding.** Detect it by deleting one species from a known gene. Its vote should vanish, not turn negative.
- **Strand.** RFC sees only gap lengths. CSF sees codons, so a minus-strand gene scored forward looks noncoding. Detect it by scoring all six frames and checking which wins.
- **Pairwise codon scores summed over species.** Shared branches get counted more than once. Detect it by duplicating one species. A summed score roughly adds that pair again, while a tree likelihood with a zero-length branch barely moves.
- **Likelihood underflow.** Multiplying column probabilities returns 0 for long ORFs. Sum logs, and use log-sum-exp over ancestral states.
- **Ratio above 1 read as "coding".** Candidates are mostly noncoding, so the threshold must include prior odds. Detect it by scoring random regions and counting the calls.
- **Sensitivity and specificity swapped.** The book (page 79) gives 99.9% specificity and 99% sensitivity for yeast RFC. The slide table shows 99.9% of about 4000 named genes accepted and 99% of about 300 intergenic regions rejected. Use the slide table.
- **First stop ends the test.** Score past the stop for read-through. See [choose the signature](signature-choice.md).

## Verify on a toy case

Reference `ATGGCTGAAACCGGTTAA`. A frame offset k counts aligned pairs where (reference position - query position - k) is divisible by 3. Positions count ungapped bases from 0.

| Query alignment      | Matches at offsets 0, 1, 2 | RFC           |
| -------------------- | -------------------------- | ------------- |
| `ATGGCT---ACCGGTTAA` | 15, 0, 0                   | 15/15 = 1.000 |
| `ATGGCT-AAACCGGTTAA` | 6, 11, 0                   | 11/17 = 0.647 |
| `ATGGCT-AAA-CGGTTAA` | 6, 3, 7                    | 7/16 = 0.438  |
| `ATGGCT-AAA-CGG-TAA` | 9, 3, 3                    | 9/15 = 0.600  |

A compensating pair scores high. Reference `ATGGCTGA-AACCGGTTAA` against query `ATGGCT-AGAACCGGTTAA` gives 16/17 = 0.941.

CSF with made-up column probabilities (coding, noncoding): identical (0.7, 0.7), synonymous (0.2, 0.02), stop gained (0.001, 0.02).

- Identical plus two synonymous columns: 0 + 10 + 10 = 20.00 decibans.
- Adding one stop column: -13.01, for a total of 6.99 decibans.
- With prior odds 893:15564 (the slide's test set sizes, used as an example), posterior coding is 0.85 at 20 decibans and 0.22 at 7. Posterior 0.5 needs 12.4 decibans.
- 200 columns of probability 0.01 multiply to 0.0 in double precision. The log10 sum is -400.

## Source

- RFC: Lecture04 slides "Signature 1: reading frame conservation" and "Revisiting gene content with RFC test"; book 4.5.1, pages 78-79.
- CSF: Lecture04 slides "Codon evolution can be modeled as a Bayesian network" through "Likelihood ratio"; book 4.5.2, pages 79-82; genetic code point, page 82.
- Short regions and segmentation: book 4.5.3, pages 82-83. Species and length tradeoff: Lecture04 slide "Sensitivity/specificity tradeoffs".
