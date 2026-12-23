---
name: compbio-metabolic-modeling
description: Reviews and debugs metabolic flux models and microbiome abundance analyses. Use when building, porting or judging FBA, COBRA-style or stoichiometric-matrix code, gene knockout or essentiality calls, expression-constrained or dynamic FBA, solver output mismatches, or 16S/metagenomic relative-abundance correlations and classifiers.
---

# Metabolic modeling and microbial communities

This lens settles whether a flux prediction or an abundance finding follows from the data, or from how the model or normalization was set up.

## Write down the model first

For a flux model, name these before reading or writing code:

- `S`, metabolites by reactions. Negative entries are consumed, positive are produced.
- Which metabolites are internal. At steady state `S v = 0` for them, as an equality.
- Lower and upper bounds on `v`, and the source of each finite bound (measured uptake, diffusivity limit, expression, arbitrary default).
- The sign convention for exchange reactions.
- The objective `c`, and whether it is a biological claim or a probe of capacity.
- What makes the answer unique. An LP gives a unique optimal value, often not a unique `v`.

For an abundance analysis, name the counts, the fractions derived from them, the unit of replication (subject, not sample), and which labels are already known.

## Route by question

- Is the network encoded correctly, and can it make something from nothing? [Stoichiometric model](references/stoichiometric-model.md)
- Do the objective, optimum, knockout calls or validation support the claim? [FBA results](references/fba-results.md)
- Do expression data, regulation or time change the bounds correctly, and is the effect real and specific? [Conditions and time](references/conditions-and-time.md)
- Could a taxon correlation, classifier or transfer call come from normalization or study design? [Microbial abundance](references/microbial-abundance.md)

Choosing a kinetic model instead is justified only if the question is about transients or concentrations and you have rate parameters for this organism. Steady-state models need stoichiometry and a few flux bounds, and say nothing about concentrations.

## Non-negotiable checks

- **Closed system.** Set every uptake bound to 0 and maximize each output and biomass. Passes if every value is 0 within solver tolerance.
- **Residual.** Compute `S v` for the returned solution. Passes if the largest absolute entry is within solver tolerance and every `v` is inside its bounds.
- **Degeneracy.** Before reporting or diffing a flux value, compute its min and max with the objective fixed at the optimum. Passes if the range is a point, or the report gives the range.
- **Parity.** When porting, compare the optimal value and flux ranges across implementations, not one flux vector from each.
- **Knockouts.** Map gene to reaction set before closing bounds. Passes if each knockout lists the reactions it disabled and an empty list is explained.
- **Expression effects.** Compare against control-versus-control, resampled data and shuffled gene labels ([null model](../compbio-principle-null-model/SKILL.md)).
- **Fractions.** Never call a taxon interaction from Pearson correlation of relative abundances. Passes if the analysis uses log ratios or a compositional method, and survives a shuffle test.

## Sources

- Galagan guest lecture slides, "Introduction to Steady State Metabolic Modeling".
- 2010 scribe notes, `Lecture_20_Metabolic_Pathways`.
- 2010 scribe notes, `lecture22` (Alm, bacterial genomics, December 3 2010).
- Book (6.047 Fall 2015 notes), chapter 23, pages 363 to 380, and chapter 6, pages 113 to 122. Page numbers are the ones printed in the page footers.
