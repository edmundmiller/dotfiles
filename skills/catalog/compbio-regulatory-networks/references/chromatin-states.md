# Chromatin states

## When this matters

- Running, porting or reviewing a ChromHMM or Segway style segmentation.
- Choosing the number of states, bin size, mark set or how to combine cell types.
- Two runs give different state maps.
- Interpreting a state as "enhancer" or using it to explain a GWAS variant.

## Model

Bins of 200 bp. Each bin is a binary vector over M marks (see binarization in [peaks and replicates](peaks-and-replicates.md)). Hidden state per bin. Each state k has independent Bernoulli emission probabilities p_k1..p_kM. Emission of vector v is the product over marks of p^v * (1-p)^(1-v). Transitions between states. Parameters learned by Baum-Welch with no labels. Recurrences, scaling and decoding are in [compbio-hmm](../../compbio-hmm/SKILL.md).

The assumption is independence of marks given the state, not independence of marks overall.

## Rules

| Situation                                                    | Choice                                                                                   | Reason                                                                  |
| ------------------------------------------------------------ | ---------------------------------------------------------------------------------------- | ----------------------------------------------------------------------- |
| Signal is noisy counts, goal is interpretable states         | Binarize per mark per bin                                                                | robust to learn and easy to read                                        |
| Need base-pair resolution or signal levels                   | Segway or a continuous emission model                                                    | ChromHMM trades resolution for speed                                    |
| Choosing state count                                         | Start larger than needed, prune while states of interest survive                         | BIC on a whole genome favors more states than are biologically distinct |
| Fitting each state count                                     | Several random initializations, keep the best likelihood                                 | Baum-Welch finds local optima                                           |
| Comparing models of different size                           | Nested initialization from the large model                                               | random restarts can miss states and confound the comparison             |
| Same marks in every cell type, want shared state definitions | Concatenate genomes (ENCODE: 9 marks, 9 cell types, 15 states)                           | one dictionary, per-cell annotations                                    |
| Want states defined by cell-type pattern                     | Stack marks into one long vector                                                         | captures specificity, but parameters grow fast                          |
| Different mark sets per cell type                            | Treat absent marks as missing in EM, or train separately and match emissions             | an absent assay is not an observed 0                                    |
| Naming a state                                               | Use emissions plus held-out enrichments (TSS, gene bodies, DNase, conservation, repeats) | marks used for training cannot validate the name                        |
| Enrichment statistics per state                              | Use posterior assignments                                                                | that is what the published enrichments are based on                     |

## Pitfalls

- **State numbers are arbitrary.** Detect: match states between runs by correlation of emission vectors, then report the confusion matrix. Never diff state IDs.
- **Missing mark encoded as 0.** The state learns "this cell type lacks the mark". Detect: check per-track fraction of ones before training. A track at exactly 0 is suspect.
- **Artifact states.** In the 51-state model, states 48-51 showed high frequency for many marks plus non-specific antibody signal, over repeats. Detect: overlap each state with repeats and with the input control.
- **Violated independence.** Correlated marks get counted twice. Detect: per state, compare observed pairwise mark co-occurrence with the product of the marginals.
- **Raw probability underflow.** Products over 41 marks and millions of bins need logs or scaling. Detect: any zero or -inf likelihood.
- **Depth differences read as biology.** A genome-wide lambda per mark ties calls to sequencing depth (beyond course). Detect: compare fraction of present bins per mark across cell types before comparing states.
- **State treated as function.** An enhancer-like state is a candidate. Linking it to a gene used correlated activity across cell types, checked against eQTLs. Detect: ask which independent data supports the link.

## Verify on a toy case

State p = (0.9, 0.2, 0.7, 0.1), observation v = (1, 0, 1, 0):

- emission = 0.9 * 0.8 * 0.7 * 0.9 = 0.4536.
- A port that multiplies only the present marks gets 0.63 and is wrong. Absent marks contribute 1-p.

Free parameters for K states and M marks, including initial probabilities: (K-1) + K(K-1) + K*M. K = 2, M = 3 gives 9. K = 51, M = 41 gives 4691.

Recovery test: sample bins from a 2-state model with p = (0.9, 0.9) and (0.1, 0.1) and self-transition 0.99. Training must recover both emission vectors up to state order.

## Source

Lecture 14 slides "Data binarization", "Cartoon illustration of ChromHMM", "Model selection", "ENCODE: nine marks in nine cell types". Scribe `lecture14_scribe_notes`. Book ch. 19: data and emissions p. 285, transitions and state number pp. 286-287, model-fit check p. 287, results and repetitive states pp. 287-288, concatenation, stacking and missing data pp. 288-289, ChromHMM and Segway p. 290.
