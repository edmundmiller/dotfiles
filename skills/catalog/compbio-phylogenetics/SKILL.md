---
name: compbio-phylogenetics
description: Reviews tree inference and phylogenomics code and analyses. Use when building, porting or debugging distance, parsimony or likelihood trees (NJ, UPGMA, Fitch, Felsenstein), choosing substitution models, reading bootstrap support, calling orthologs, duplications or losses, or explaining gene tree vs species tree conflict.
---

# Phylogenetics

This lens settles what a tree can support: which method fits the data, whether the implementation computes the score it claims, and which evolutionary events the tree shows.

## Write down the model first

Before coding or judging, state these:

- Input: n sequences by m aligned columns. Say how you treat gaps and ambiguous characters. Alignment errors belong to [compbio-alignment](../compbio-alignment/SKILL.md).
- Object: a gene tree (leaves are genes) or a species tree (leaves are species).
- Tree: rooted or unrooted. Branch lengths mean nothing (cladogram), substitutions (phylogram) or time (chronogram).
- Substitution model: `P(b | a, t)`, base frequencies, and which events it ignores. The course models assume independent sites and independent branches.
- Score: distance misfit, minimum changes (parsimony), `P(D | T, B)` (likelihood) or `P(T, B | D)` (posterior), with D the alignment, T the topology and B the branch lengths.

The likelihood recurrence for one column, with children l and r:

```
L[i][a] = (sum_b P(b|a,t_l) * L[l][b]) * (sum_c P(c|a,t_r) * L[r][c])
site likelihood = sum_a pi[a] * L[root][a]
```

## Route by question

- Which distance correction, UPGMA or neighbor joining, or why does a ported distance tree differ? [Distances and distance trees](references/distances-and-distance-trees.md)
- Parsimony, likelihood or posterior, and does the scorer compute it correctly? [Parsimony and likelihood](references/parsimony-and-likelihood.md)
- Did the search find a good tree, and how much should we trust a split? [Search and support](references/search-and-support.md)
- Are these genes orthologs, was there a duplication or loss, or why do gene trees disagree? [Gene trees and species trees](references/gene-trees-and-species-trees.md)

## Non-negotiable checks

- Name the object, rooting and branch length unit. Pass: each downstream use of the tree is valid for them. A neighbor joining root carries no information.
- Check the data fit the distance formula. Pass: every Jukes-Cantor input has `p < 0.75`, and the code reports saturated pairs instead of emitting NaN or a capped value silently.
- Test a likelihood engine on a tiny tree. Pass: site likelihoods summed over all `4^n` leaf patterns equal 1.
- Compare two implementations by split sets, scores and branch lengths. Pass: each difference is explained by a named tie, rooting or model choice. Newick string equality is not the test.
- Report support for each split you interpret. Pass: the report states the resampling unit, replicate count and tie handling.
- Before reporting duplications or losses, state how the gene tree was rooted. Pass: the calls are rerun under other plausible roots and weak splits, and unstable calls are labeled.

## Sources

2010 `Lecture15_Phylogenetics` slides, `lecture15_scribe_notes`, `lecture16_scribe_notes`. 6.047/6.878 Fall 2015 compiled notes, chapter 27 (molecular evolution and phylogenetics, printed pp. 399-422) and chapter 28 (phylogenomics II, pp. 423-440). Page numbers are the ones printed in the page footers.

Related: [compbio-evolutionary-signatures](../compbio-evolutionary-signatures/SKILL.md) for synonymous and non-synonymous rates, [compbio-population-genetics](../compbio-population-genetics/SKILL.md) for Wright-Fisher and the coalescent, [compbio-expression-clustering](../compbio-expression-clustering/SKILL.md) for hierarchical clustering linkage.
