---
name: compbio-evolutionary-signatures
description: Judges what cross-species genome comparisons show. Use when building, porting or reviewing conservation tracks, dN/dS, PhyloCSF or reading-frame tests, conserved TF or miRNA sites, assemblies, whole-genome alignments, orthologs or duplications, or when debugging a "conserved, therefore functional" claim.
---

# Evolutionary signatures

This lens decides what a comparative-genomics result can claim. Total conservation says a region is under selection. The pattern of tolerated change says which function is being selected.

## Write down the model first

Name these before coding or judging.

1. **Data.** A species by column alignment in reference coordinates, with strand, gaps and missing sequence kept distinct.
2. **Tree.** Topology and branch lengths in substitutions per site. State the total branch length.
3. **Unit scored.** Base, codon column, window, ORF, hairpin, motif instance or gene pair.
4. **Two hypotheses.** The function you test for and the null it must beat. The score is a log likelihood ratio between them, or an enrichment over matched controls.
5. **Claim type.** "A fraction of the genome is constrained" and "this element is constrained" need different evidence.

## Route by question

- Which function does this pattern of change support (coding, read-through, RNA, miRNA, motif, overlapping)? [Choose the signature](references/signature-choice.md)
- Is this ORF or exon protein-coding, or does a reading-frame or codon score look wrong? [Coding signatures](references/coding-signatures.md)
- Is this particular TF or miRNA target site conserved beyond chance? [Motif instances](references/motif-instances.md)
- Is this region constrained at all, and does the data have the power to say so? [Constraint tests](references/constraint-tests.md)
- Are the sequences complete and really corresponding (assembly, whole-genome alignment, orthologs, duplications)? [Assembly, alignment and orthology](references/correspondence.md)

Related lenses:

- Alignment recurrences, scoring and gaps: [compbio-alignment](../compbio-alignment/SKILL.md)
- Substitution models, likelihood on a tree, gene trees: [compbio-phylogenetics](../compbio-phylogenetics/SKILL.md)
- Discovering new motifs: [compbio-motif-discovery](../compbio-motif-discovery/SKILL.md)
- Predicting RNA structure: [compbio-rna-structure](../compbio-rna-structure/SKILL.md)
- Segmenting a genome into element states: [compbio-hmm](../compbio-hmm/SKILL.md)

Principles to apply: [null model](../compbio-principle-null-model/SKILL.md) for any conservation claim, [log-odds scores](../compbio-principle-log-odds-scores/SKILL.md) for any score or threshold, [generative model first](../compbio-principle-generative-model-first/SKILL.md) when choosing a method.

## Non-negotiable checks

- **Null is matched and named.** Passes when the output states the background (neutral or noncoding model, or controls matched for composition and frequency) and region type.
- **Tree is used.** Passes when two equally close species add less evidence than two distant ones. Species counts and summed pairwise distances fail this.
- **Missing is not lost.** Passes when a species with no aligned sequence does not count as evidence against the element.
- **Strand and frame are explicit.** Passes when a reverse-complemented input gives the same call with mirrored coordinates, for coding tests.
- **Scores are summed in log space.** Passes when a long alignment returns a finite score.
- **Test count is accounted for.** Passes when the report gives how many windows or instances were tested and the expected number of chance hits.
- **Controls run.** Passes when known elements of the class are accepted and random regions are rejected at the chosen threshold, with both rates reported.

## Sources

- 2010 slides: Lecture04 Comparative genomics I; Lecture05 Comparative genomics II; Lecture05 Comparative genomics III, evolution; Lecture05 Genome assembly, alignment and duplication.
- 2010 scribe notes: scribeNotesL05.
- 6.047 Fall 2015 compiled notes, chapter 4, printed pages 64-90, and chapter 5, pages 93-110. Page numbers are the ones printed in the text.
