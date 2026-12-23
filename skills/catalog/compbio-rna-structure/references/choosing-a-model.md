# Choosing a model and output

## When this matters

You are picking a folding tool or flag, reading its output, or reviewing a claim that "this RNA forms structure X".

## Decision table

| Situation                                                  | Choose                                       | Reason                                                                          |
| ---------------------------------------------------------- | -------------------------------------------- | ------------------------------------------------------------------------------- |
| Teaching, testing a DP skeleton, fast upper bound on pairs | Nussinov (max pairs)                         | It ignores stacking, which contributes most of the stability.                   |
| One sequence, need one structure                           | Zuker MFE with loop energies                 | Energies are measured per loop and summed.                                      |
| Claim rests on a specific stem or accessible site          | McCaskill pair probabilities                 | RNA exists as an ensemble and a very different suboptimal structure may matter. |
| Homologs with real sequence variation                      | Consensus folding (RNAalifold)               | It averages energies and adds a covariance term.                                |
| Alignment plus tree, want a probabilistic model            | Phylo-SCFG (Pfold, EvoFold)                  | It scores paired columns and single columns with an evolutionary model.         |
| Training data but no trusted physics for your setting      | SCFG                                         | Parameters are probabilities, not measured energies.                            |
| Pseudoknot suspected or known                              | A pseudoknot-aware method (beyond course)    | The recurrences here cannot output crossing pairs.                              |
| RNA-RNA interaction, kinetics, co-transcriptional folding  | A different tool                             | The notes list these as separate problems.                                      |
| Question is 3D shape or catalysis                          | Do not answer from secondary structure alone | Tertiary structure is out of scope of these methods.                            |

Analogies when translating between frameworks:

| Thermodynamic      | SCFG               | HMM                  |
| ------------------ | ------------------ | -------------------- |
| MFE                | CYK                | Viterbi              |
| Partition function | Inside and outside | Forward and backward |

CYK returns the most probable parse. With an ambiguous grammar that is not the most probable structure, because one structure's probability is split across parses. The course's example grammar is ambiguous (`S -> aS | Sa | SS | ...`). Sum over parses or use an unambiguous grammar (beyond course).

## Pitfalls

- **MFE reported as "the structure".** Detect it by asking for the MFE structure's probability and the probabilities of the key pairs.
- **Dot plot read as one structure.** Two high-looking pairs can be mutually exclusive. Detect it when the probabilities for one base over all partners are split.
- **Pseudoknot silently lost.** A parser that keeps only `()` drops `[]` pairs. Count pairs in and out of every format conversion.
- **Pair-count model used for a biological conclusion.** It has many tied optima. Count co-optimal tracebacks.
- **Temperature ignored.** Some riboswitches and thermosensors change conformation with temperature or ligand. A default 37 C fold without ligand describes one condition.

## Verify on a toy case

Sequence `GGGAAACCC`, Watson-Crick plus GU, hairpin length at least 3, and each pair multiplies the structure's weight by 2.

- Structures: 20. By pair count 0, 1, 2, 3 there are 1, 9, 9, 1.
- `Z = 1 + 9*2 + 9*4 + 1*8 = 63`.
- The best structure is unique, `(((...)))`, with probability `8/63 = 0.127`.
- P(G1 pairs C9) is `26/63 = 0.413`.

So a unique MFE structure can hold only 13% of the ensemble.

Energy gaps at 37 C: `RT = 0.0019872 * 310.15 = 0.6163 kcal/mol`. A structure 1 kcal/mol below another is `exp(1/0.6163) = 5.07` times as probable.

Pseudoknot parse check: `((..[[..))..]]` has 4 pairs, (1,10), (2,9), (5,14), (6,13). A `()`-only parser returns 2. Pairs (1,10) and (5,14) satisfy `1 < 5 < 10 < 14`, so they cross.

## Source

- Structure graph and pseudoknot rule: deck "Formal definition of RNA secondary structure as graph", book p. 177.
- Stacking limitation: deck "Limitation of Nussinov's energy model", book p. 179.
- Ensemble, Boltzmann factor, dot plot: deck "RNA structures in the thermodynamic ensemble", book pp. 181-182.
- Consensus folding: deck "Combining phylogenetic information and thermodynamics", book p. 183.
- SCFG analogies and grammar: deck "Context free grammars" and "Algorithms for stochastic context free grammars", book pp. 184-185.
- Riboswitches: book p. 175. Open problems: book p. 186.
