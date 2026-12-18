# What caused the difference?

Compare run records before attributing a gain. Check the data version or hash, split, seed, code revision, scoring definition and tuning budget. Record the relevant identifiers with the experiment so others can reproduce it.

For a single-change claim, compare both arms on the same snapshot with matched seeds and equal tuning effort. If several factors changed together, report the joint difference and identify the missing contrast. A new split and a refreshed input table can confound an apparent feature gain even when both runs completed correctly.

Fix shared thresholds and filters before seeing held-out results. Choosing a different hit definition for each model after seeing its scores changes the question. Disclose exploratory choices and confirm on independent data before making a confirmatory claim.

Estimate variability across paired runs on seeds or splits unused for tuning. If only one pair exists, distinguish its observed delta from evidence of a repeatable effect.
