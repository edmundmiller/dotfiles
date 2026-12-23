# Classifier evaluation

## When this matters

- Building or reviewing a classifier on expression or integrated features.
- Judging a reported accuracy, sensitivity or specificity.
- Porting naive Bayes or SVM scoring code and matching its decisions.

## Decisions

| Situation                                        | Choice                                               | Reason                                               |
| ------------------------------------------------ | ---------------------------------------------------- | ---------------------------------------------------- |
| Several weak, roughly independent evidence types | Naive Bayes on per-class feature distributions       | Each distribution is estimated separately            |
| Features strongly coupled within a class         | Model them jointly or drop duplicates                | Naive Bayes counts the same evidence twice           |
| Only the boundary matters, many dimensions       | SVM, linear first                                    | It fits the boundary without modeling each class     |
| Data not linearly separable                      | Kernel, tuned by cross-validation                    | A flexible kernel can give each point its own region |
| Training class mix differs from the real one     | Set priors from outside knowledge                    | Counting the training set copies its sampling bias   |
| Binned features with empty bins                  | Add a pseudocount to every bin                       | One zero vetoes all other evidence                   |
| Errors have unequal cost                         | Set the threshold from a loss function               | G > 0 only minimizes the count of errors             |
| Low-confidence predictions are harmful           | Allow "no call" and report its rate                  | Accuracy on called samples alone overstates          |
| Few labels, many unlabeled points with structure | Cluster, then classify, and label it semi-supervised | Neither method alone uses both                       |

## Rules

- Naive Bayes score: G = log[P(C1)/P(C2)] + Σ_i log[P(x_i|C1)/P(x_i|C2)]. Choose C1 when G > 0. Sum logs, do not multiply probabilities. See [log-odds scores](../../compbio-principle-log-odds-scores/SKILL.md).
- Choose features, scaling, bins, pseudocounts, kernel and C from training data only. Inside cross-validation, repeat every one of those steps per fold (beyond course).
- Transform a new sample with the training set's mean and sd.
- Report sensitivity TP/(TP+FN), specificity TN/(TN+FP), the class counts and the prior. For a rare class also report precision TP/(TP+FP) (beyond course).
- Grow the training set against a holdout. A flat accuracy curve suggests more data will add little.
- A higher SVM C penalizes training errors more and can generalize worse.

## Pitfalls

- **Selection leakage.** Genes picked on all samples make cross-validation look strong on noise. Detect it by shuffling the labels and rerunning the whole pipeline (beyond course). Accuracy must fall to chance.
- **Training accuracy reported as performance.** Count which samples shaped the model. In the leukemia study, 36 of 38 is on the training set and 29 of 34 is on independent samples. The other 2 and 5 samples got no call.
- **Specificity read as precision.** At a low prior, a small false positive rate still yields many false positives.
- **Priors implied by maximum likelihood.** Comparing likelihoods alone assumes equal priors. Check for the prior term in the code.
- **Sign conventions in ports.** The course writes w·x + b. Some libraries subtract an offset (beyond course). Compare raw decision values, not only predicted classes, and include points near the boundary.
- **Kernel does not match its claimed map.** (1 + x·y)^2 corresponds to (1, √2·x, x²), not to (x, x²) as the 2015 text implies.

## Verify on a toy case

**Priors and double counting.** P(mito) = 1500/21000. Feature 1 has P = 0.8 for mito and 0.1 otherwise. Feature 2 has 0.6 and 0.2.

| Model                   | Posterior odds                         | P(mito given both) |
| ----------------------- | -------------------------------------- | ------------------ |
| Correct                 | 24/13 = 1.846, G = 0.613 (natural log) | 0.6486             |
| Feature 1 counted twice | 192/13 = 14.77                         | 0.9366             |
| Equal priors            | 24                                     | 0.96               |

**Pseudocount.** Five bins with counts 7, 2, 3, 1, 0 become 8/18, 3/18, 4/18, 2/18, 1/18 after adding one to each.

**Precision.** Sensitivity 0.71 and specificity 0.99 on 1500 positives and 19500 negatives give TP = 1065, FP = 195, precision 0.845. With balanced classes precision is 0.986.

**Leakage.** Four samples with labels 0,0,1,1 and all 16 binary features of length 4, so no feature is informative in advance. The classifier predicts a test sample with a selected feature's value, keeping features that match the labels.

- Select on all 4 samples, then leave one out: accuracy 100%.
- Select inside each fold on 3 samples: two features fit, one right and one wrong on the held-out sample. Expected accuracy 50%.

**Kernel.** For x = 2, y = 3: (1 + xy)^2 = 49, which equals the dot product under (1, √2·x, x²). The map (x, x²) gives 42. The classes {±3, ±4, ±5} and {-2..2} are not separable by one threshold on x but are separated by x² > 6.5.

## Source

- Bayes decision rule, discriminant, naive Bayes: 10B slides "Bayesian Classification"; book ch. 16 pp. 242-243 and 245.
- Loss function, training and holdout sets, Laplace correction, priors: book pp. 243-245.
- Sensitivity, specificity, threshold tradeoff, mitochondrial classifier at 71% and 99%: book p. 246.
- SVM margin, kernels, cross-validation, C and overfitting: 10B slides "Support Vector Machines"; book pp. 247-248.
- Leukemia results, independent set scaled by training means, rejection of low-confidence calls: 10B slides "Results"; book p. 249.
- Semi-supervised learning: book p. 250.
