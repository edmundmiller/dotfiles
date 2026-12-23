---
name: compbio-principle-log-odds-scores
description: "Apply when a score, weight matrix, substitution matrix or threshold appears in sequence or genomics code: name the two models it compares before trusting, porting or tuning it."
disable-model-invocation: true
---

# A score is a log-odds ratio

Every additive score in sequence analysis is, or should be, log(P(data | signal model) / P(data | background model)). Substitution matrices, PWM scores, conservation scores and HMM path scores all have this shape. Treat a score you cannot write in this form as unexplained.

Before you use, port or tune a score:

- Name the signal model and the background model. For a substitution matrix these are the aligned-pair frequencies p(a,b) and the product of base frequencies q(a)q(b). For a PWM they are the column frequencies and the genomic base composition.
- Name the log base and any scaling or rounding. BLOSUM62 is in half-bits, rounded to integers (beyond course). HOMER motif scores are natural log against its background frequencies (beyond course; HOMER 4.11 `cpp/Motif.cpp`). Mixing bases silently shifts every threshold.
- Check that the expected score under the background is negative. Local alignment and seed extension depend on it. With a positive expectation, random sequence extends forever and every hit looks long.
- Check where the background came from. A uniform 0.25 background on a GC-rich genome inflates scores for GC-rich motifs.
- Add pseudocounts before taking logs. A zero frequency becomes negative infinity and vetoes a whole sequence.

The sign you skipped this is a threshold copied from another tool, organism or matrix with no record of which background it assumed.

## Verify on a toy case

Uniform background q = 0.25. Identical pairs each have p = 0.15. The 12 mismatched pairs share the remaining 0.4 equally.

- Match score: log2(0.15 / 0.0625) = 1.263 bits.
- Mismatch score: log2(0.0333 / 0.0625) = -0.907 bits.
- Expected score on random pairs: 4(0.0625)(1.263) + 12(0.0625)(-0.907) = -0.364. Negative, so local alignment is valid.

A port that gets these three numbers right has the score model right.

## Related

- Alignment scoring and E-values: [compbio-alignment](../compbio-alignment/SKILL.md)
- PWMs and information content: [compbio-motif-discovery](../compbio-motif-discovery/SKILL.md)
- Significance of a score: [compbio-principle-null-model](../compbio-principle-null-model/SKILL.md)

## Sources

Lecture 3 (2010 slides "Sequence alignment II", probabilistic interpretation of score matrices). Book ch. 3, p. 60 (substitution matrix as likelihood ratio). Book ch. 17, p. 257 (background distribution and pseudocounts).
