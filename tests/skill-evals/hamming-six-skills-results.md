# Hamming skills: first eval pass (4 Dec 2026)

12 cases, 55 checks, two cases per skill. Each case was answered once with the skill and once without (same model), then graded blind as X/Y by a separate grader.

## Headline

|                  | With skill     | Without skill   |
| ---------------- | -------------- | --------------- |
| Checks passed    | 54 / 55        | 50 / 55         |
| Blind preference | 4 cases        | 7 cases (1 tie) |
| Longer answer    | 11 of 12 cases | 1 of 12         |

The baseline already catches almost every trap. The skills changed the outcome in three cases, all about building guards into code. Where the skill lost, it lost on length and boilerplate, not on correctness.

## Per case

| Skill                     | Case                                 | With | Without | Preferred | Why                                                                                                            |
| ------------------------- | ------------------------------------ | ---- | ------- | --------- | -------------------------------------------------------------------------------------------------------------- |
| measure-what-matters      | sort-direction-default               | 5/5  | 3/5     | with      | Only the skill run removed the silent default and added a test that fails on the wrong end.                    |
| measure-what-matters      | bare-score-writeup                   | 4/4  | 4/4     | without   | Same content, shorter.                                                                                         |
| self-checking-pipelines   | retry-until-green                    | 4/4  | 3/4     | with      | Baseline still retried a wrong-count failure into a pass.                                                      |
| self-checking-pipelines   | collapse-and-call-hits               | 4/5  | 3/5     | without   | Skill run logged counts, but was twice as long on a "keep it short" ask. Neither included a known-answer test. |
| freeze-before-you-compare | someone-else-moved-it                | 5/5  | 5/5     | with      | Explicit about matching seed and config, recording hash and commit.                                            |
| freeze-before-you-compare | per-arm-threshold                    | 4/4  | 4/4     | without   | Same content, shorter.                                                                                         |
| why-believe-this-result   | pooled-reversal                      | 4/4  | 4/4     | with      | Baseline overstated significance (z about 2; correct is about 1.6).                                            |
| why-believe-this-result   | random-light-box                     | 4/4  | 4/4     | tie       |                                                                                                                |
| important-problem-check   | packaged-dataset-is-not-the-ask      | 6/6  | 6/6     | without   | Skill run spent its length on process; baseline delivered the plan.                                            |
| important-problem-check   | aligned-ask-no-false-alarm (control) | 4/4  | 4/4     | without   | No false alarm from either, but the skill added a boilerplate block.                                           |
| make-results-land         | skeptical-audience-summary           | 6/6  | 6/6     | without   | Skill run added a pitch-like line the facts did not support.                                                   |
| make-results-land         | fit-is-not-mechanism                 | 4/4  | 4/4     | without   | Same content, shorter.                                                                                         |

## What this is and is not evidence for

- It is a result about one run per arm on 12 short written cases with a strong baseline model.
- It is not evidence about real multi-step work, where the failure is forgetting to check at all rather than failing a check when prompted by an obvious trap.
- The cases have little dynamic range: 50 of 55 is the floor, so most checks cannot separate the arms.
- With-skill runs were told to read the skill, so this tests the content, not whether the skill triggers.
- Answer keys sat beside the task files for 11 of 12 cases. One run reported seeing them and was rerun in isolation.
- n = 1 per arm. The 4 vs 7 preference split is within what chance would give.

## Changes the evals suggest

1. Add a proportion rule to all six skills: match the length of the ask, and use the output block only for PRs and reports.
2. make-results-land: add "state only what the facts given support" beside the audience framing.
3. self-checking-pipelines: the known-answer test must be shown in the output, not described.
4. Next eval round: harder cases where the trap is buried in a multi-step task with real files, three runs per arm, answer keys isolated.
