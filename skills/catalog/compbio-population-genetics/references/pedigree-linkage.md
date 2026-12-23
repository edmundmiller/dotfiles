# Pedigree linkage

## When this matters

Analyzing families with a trait, porting or debugging LOD score code, or choosing between a pedigree study and a population association study.

## Study design

Cases or pedigrees needed, from lecture 17:

| Variant | Frequency | Odds ratio | Cases for genome-wide association | Pedigrees for linkage |
| ------- | --------- | ---------- | --------------------------------- | --------------------- |
| NOD2    | 5%        | 3.0        | 435                               | 1,400                 |
| IL23R   | 7%        | 0.33       | 817                               | about 30,000          |
| ATG16L1 | 50%       | 1.4        | 1,360                             | about 40,000          |

These are complex-disease loci, and even NOD2 needed fewer cases than pedigrees. Use linkage for highly penetrant variants that segregate in families. Use association for common variants of small effect. Linkage gives a 10-50 Mb region, so plan fine mapping and sequencing after it.

## Algorithm choice

| Situation                           | Choice                                        | Reason                                                                           |
| ----------------------------------- | --------------------------------------------- | -------------------------------------------------------------------------------- |
| Large pedigree, one or few markers  | Elston-Stewart peeling                        | Linear in individuals, exponential in markers, assumes no inbreeding.            |
| Small pedigree, many markers        | Lander-Green HMM                              | Linear in markers, exponential in pedigree size.                                 |
| Dense informative data              | Multipoint                                    | Single markers lose information when parents are homozygous or data are missing. |
| Inheritance model known (Mendelian) | Parametric LOD                                | It needs allele frequency and penetrance.                                        |
| Model unknown                       | Nonparametric, allele sharing among affecteds | Guessed parameters distort parametric scores.                                    |

In Lander-Green the hidden state is the inheritance vector, one bit per meiosis, two per non-founder. A bit records which grandparental allele was passed on. The transition from vector `u` to `v` is `theta^d * (1-theta)^(m-d)`, with `d` the Hamming distance and `m` the number of bits. Run forward-backward for the posterior at each marker ([HMM](../../compbio-hmm/SKILL.md)). Tools include GENEHUNTER, Allegro and Merlin.

The slides write the state count as `2^(2N-F)`. There `N` is non-founders and `F` is founders, after removing founder phase symmetry. Without that reduction it is `2^(2N)`. Two implementations with different state counts should still agree on the LOD.

## LOD score

`LOD = log10( L(data | theta) / L(data | theta = 0.5) )`, where `theta` is the recombination fraction. For `n` phase-known meioses with `k` recombinants, `L = theta^k * (1-theta)^(n-k)`. With unknown phase in one family, average the likelihood over the two phases, using `k` and `n-k` (beyond course). See [log-odds scores](../../compbio-principle-log-odds-scores/SKILL.md).

A LOD of 3 is the classic threshold, a likelihood ratio of 1000.

## Pitfalls

- **LOD converted to p as `10^-LOD`.** Twice the natural-log ratio is the chi-square statistic, so LOD 3 is a one-sided pointwise p near 1e-4 (beyond course). The slides quote p = 0.001 as the linkage analogue. State which you use.
- **Family maxima added.** Add family LOD curves at the same `theta`, then maximize. Summing each family's own maximum inflates the score.
- **Phase assumed known.** Without grandparents this overstates evidence.
- **cM used as `theta` at long range.** 1 cM is about 1% recombination, but `theta` never exceeds 0.5. Use a map function such as Haldane, `theta = 0.5*(1 - e^(-2d))` with `d` in Morgans (beyond course).
- **Genotype errors read as recombination.** Unexplained double recombinants at close markers point to bad genotypes. Run Mendelian consistency checks first.
- **Inbred pedigree in Elston-Stewart.** Loops break the conditional independence. Check for consanguinity.

## Verify on a toy case

- 10 phase-known meioses, 0 recombinants: LOD at `theta = 0` is 3.01.
- Same with unknown phase: 2.71, equal to 9 phase-known meioses.
- 10 phase-known, 1 recombinant: maximum at `theta = 0.1`, LOD 1.60.
- Two phase-known families with 0 of 5 and 2 of 5 recombinants: the joint maximum is 0.84 at `theta = 0.2`. Adding the separate maxima (1.51 and 0.04) gives 1.55 and is wrong.
- Two-bit transition from `00` at `theta = 0.1`: to `00` 0.81, to `01` 0.09, to `10` 0.09, to `11` 0.01. The row sums to 1.
- Haldane: 3 cM gives `theta = 0.029`, 50 cM gives 0.316, 80 cM gives 0.399.
- Lecture 17 power example, two affected fourth cousins: maximum possible LOD about 2.4, any single marker below 1, 10 to 20 markers about 2.2. A multipoint port that scores like a single marker is not combining markers.

## Source

- Power table, multipoint example, inheritance vectors, `2^(2N-F)`, tools, threshold: lecture 17 slides.
- LOD definition, Elston-Stewart, Lander-Green and scaling: book ch. 31, pp. 481-483.
- Linkage followed by fine mapping: book ch. 31, p. 483. Parametric versus nonparametric: p. 481.
