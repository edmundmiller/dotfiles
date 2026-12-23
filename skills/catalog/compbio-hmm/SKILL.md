---
name: compbio-hmm
description: Reviews hidden Markov model design and code. Use when building, porting, reviewing or debugging an HMM segmenter, CpG island or chromatin state caller, gene finder or profile HMM, choosing Viterbi, forward or posterior decoding, training with Baum-Welch, or chasing -inf, underflow or mismatches against a reference.
---

# Hidden Markov models

This lens settles whether an HMM's states can express the signal, which quantity answers the question, whether the code computes it, and whether the parameters are trustworthy.

## Write down the model first

Name these before coding or judging.

- States. What each one means, including any sequence context, strand or frame it carries.
- Observation `x_i`. One base, codon, bin or feature vector.
- Start `a0k` and transitions `akl` from `k` to `l`. Each row sums to 1.
- Emissions `ek(x)`. For each state they sum to 1 over the alphabet.
- End state `akE`, or none. With one, the rows of `akl` plus `akE` sum to 1.
- The question: probability of a given path, of `x`, best path, per-position state, or parameters.

```
V_l(i) = e_l(x_i) * max_k V_k(i-1) * a_kl        V_k(1) = a_0k * e_k(x_1)
f_l(i) = e_l(x_i) * sum_k f_k(i-1) * a_kl        f_k(1) = a_0k * e_k(x_1)
b_k(i) = sum_l a_kl * e_l(x_{i+1}) * b_l(i+1)    b_k(N) = 1, or a_kE with an end state
P(x)   = sum_k f_k(N) * b_k(N)
P(state_i = k | x) = f_k(i) * b_k(i) / P(x)
```

Forward and Viterbi differ only in `sum` versus `max`. Time is O(K²N) for K states and N positions.

## Route by question

- Is an HMM the right model, and can its states, lengths and emissions express the signal? [Model design](references/model-design.md)
- Which number answers the question: path score, `P(x)`, Viterbi or posterior? [Decoding](references/decoding.md)
- Does this code compute the recurrence, or why does it differ from a reference? [Implementation and porting](references/implementation.md)
- Where do the parameters come from, and is the training sound? [Training](references/training.md)

Related lenses:

- Affine-gap alignment as a pair HMM: [alignment](../compbio-alignment/SKILL.md)
- Conservation or codon substitution emissions: [evolutionary signatures](../compbio-evolutionary-signatures/SKILL.md)
- Nested base pairs that an HMM cannot express: [RNA structure](../compbio-rna-structure/SKILL.md)
- Choosing the background: [null model](../compbio-principle-null-model/SKILL.md) and [log-odds scores](../compbio-principle-log-odds-scores/SKILL.md)
- Recurrences as graph search: [DP is a graph](../compbio-principle-dp-is-a-graph/SKILL.md)
- Stating the generative story first: [generative model first](../compbio-principle-generative-model-first/SKILL.md)

## Non-negotiable checks

- Normalization. Every transition row (with its end probability) and every emission row sums to 1. Use an asymmetric matrix in at least one test so a transpose fails.
- Brute force. On a short `x`, enumerate all K^N paths. The sum equals forward `P(x)` and the maximum equals the Viterbi score.
- Forward-backward identity. `sum_k f_k(i) * b_k(i)` equals `P(x)` at every `i`, not only at the ends.
- Long input. A full-length real sequence gives a finite log score, with no 0, `-inf` or `nan` from underflow.
- Implied behavior. Mean segment length `1/(1 - a_kk)` and the fraction of positions in each state are plausible for the biology, or the model uses explicit durations.
- Training. Baum-Welch without pseudocounts never lowers log `P(x)` between iterations. Expected transition counts total N-1 and emission counts total N per sequence.
- Claims. Scores are compared against a null or competing model on the same data, and accuracy is measured on data not used to fit.

## Sources

MIT 6.047/6.878. Lecture 6 (`Lecture06_HMMsI` slides, `scribelec6_2010`). Lecture 7 (`Lecture07_HMMsII` slides, `HMMs_II_Posterior_Decoding_and_Learning` scribe). Lecture 8 (`Lecture08_GeneFinding_6up5` slides, `lecture8` scribe). 6.047 Fall 2015 compiled notes, chapter 7 (pp. 129-146), chapter 8 (pp. 147-164), chapter 9 (pp. 165-172), using the page numbers printed in the page footers.
