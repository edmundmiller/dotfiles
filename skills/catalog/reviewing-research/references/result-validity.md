# Could the result be an artifact?

Identify a plausible alternative explanation and choose a check that would distinguish it from the claim. Use the smallest example that exercises the real analysis path.

- **Input error:** Compare provenance, units, joins and duplicate handling with the source. The Novartis T22 table had 40,872 rows but 22,739 distinct gene symbols. Counting rows as independent genes would change the denominator.
- **Implementation error:** Run a known-answer case that fails under the suspected mistake. Recompute the headline independently or check a conservation rule such as counts summing to the eligible population.
- **Chance fit:** Compare against a null that preserves the sampling structure. If many rules were tried, repeat selection under the null or test the chosen rule on untouched observations. A fitted pattern alone does not establish mechanism.
- **Confounding:** Compare within-group rates and denominators before pooling. Unequal sampling across cell lines can reverse a ranking even when one model wins in each line. Report strata or compare under matched weights.
- **Fragility:** Check whether plausible changes in assumptions, splits or seeds reverse the conclusion. Scope negative findings to the method and conditions tested. A successful replay supports a claim about that replay; extrapolation needs independent evidence.
