---
name: compbio-rna-structure
description: Settles how to model, implement and trust RNA secondary structure and ncRNA calls. Use when porting or debugging a folding DP (Nussinov, Zuker, McCaskill, RNAfold), reading MFE or pair probabilities, judging covariation or RNAz-style screens, or calling miRNA targets, lncRNAs or codon bias.
---

# RNA structure

Use this lens to decide which structure model answers the question, whether the code computes that model, and how much the output supports a claim.

## Write down the model first

Name these before coding or judging:

1. **Input.** One sequence, an alignment with a tree, or genome windows. State alphabet and strand.
2. **Structure space.** A set of base pairs with each base in at most one pair. The DP also forbids crossing pairs (`i<k<j` implies `i<l<j`), so it excludes pseudoknots. State the allowed pairs (Watson-Crick, with or without GU) and the minimum hairpin length.
3. **Score.** Pair counts, loop free energies, or grammar probabilities.
4. **Question asked of the space.** Best structure (min or max), sum over structures (partition function, inside), or a pair probability (inside times outside).
5. **Recurrence.** For the simplest model:

```
E[i,j] = min( E[i+1,j],
              min over k that can pair with i: E[i+1,k-1] + E[k+1,j] + beta(i,k) )
```

Sum-over-structures swaps `min` for `+` and `+` for `*`, with weight `exp(-beta/RT)`. It needs every structure counted exactly once.

## Route by question

- Is MFE, an ensemble, a consensus, a grammar or something with pseudoknots the right output? [Choosing a model](references/choosing-a-model.md)
- Does the code match the recurrence, and why do two implementations disagree? [Folding DP](references/folding-dp.md)
- Does the alignment support this structure? [Comparative evidence](references/comparative-evidence.md)
- Is this genome window a functional structured RNA? [Structure screens](references/structure-screens.md)
- Is this a miRNA target, a noncoding transcript, a translation change or a codon bias effect? [Transcript calls](references/transcript-calls.md)

## Non-negotiable checks

- **Brute force agrees.** Enumerate all structures for random sequences of length 10 to 18. MFE, Z and every pair probability match the DP.
- **Parameters are identical across tools being compared.** Alphabet (T mapped to U), GU, minimum loop, temperature, energy table and its indexing, and interior loop limit all match before any output diff is called a bug.
- **Ties are expected.** Compare the optimal score first. Then check that each traceback is valid and rescores to that score.
- **A predicted structure is not evidence of structure.** Any sequence folds. Show a null comparison, covariation or an experiment.
- **MFE is not the whole answer.** Report the probability of the pairs the conclusion depends on.
- **Screen hits carry a false positive estimate.** State the null, the number of windows and strands tested, and how the hit rate on shuffled input compares.

## Related lenses

- [HMM](../compbio-hmm/SKILL.md) for Viterbi and forward-backward. An SCFG adds the nesting an HMM cannot express.
- [DP is a graph](../compbio-principle-dp-is-a-graph/SKILL.md) for min, sum and traceback as one computation.
- [Null model](../compbio-principle-null-model/SKILL.md) and [log-odds scores](../compbio-principle-log-odds-scores/SKILL.md) for screen scoring.
- [Evolutionary signatures](../compbio-evolutionary-signatures/SKILL.md) for conservation tests on alignments.

## Sources

Page numbers are the printed page footers of the 2015 compiled notes. The contents page lists each one 2 lower.

- 2010 deck `Lecture09_RNAstructure_6up` (Washietl): Nussinov, loop energy model, Zuker recursions, McCaskill, mutual information, RNAalifold, RNAz, SCFGs, genome screens.
- 2010 scribe notes `rna_scribe_notes`.
- Book ch. 10 pp. 173-189 (folding), ch. 11 pp. 191-197 (codon usage, translation), ch. 12 p. 208 (lincRNAs), ch. 13 pp. 211-217 (small RNAs).
