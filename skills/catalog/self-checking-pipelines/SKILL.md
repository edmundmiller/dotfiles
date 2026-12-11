---
name: self-checking-pipelines
description: Use when building or debugging a multi-stage pipeline, grader, benchmark harness or unattended run, to add redundancy so errors are caught where they are made and failures name the faulty stage.
---

# Self-checking pipelines

Source: Hamming, _The Art of Doing Science and Engineering_, ch. 4 (software), ch. 10 to 12 (coding theory and error-correcting codes), ch. 19 (simulation reliability). Hamming invented error-correcting codes after asking of a machine that could detect an error: why can it not locate where it is? His general principle: "Without redundancy ... there can be no check on the reliability." Low redundancy means many undetected errors.

`why-believe-this-result` checks a result after the fact. This skill builds the checks into the pipeline so the next wrong result announces itself.

## When to run it

- Writing or reviewing a grader, scorer, prep script or data pipeline.
- Setting up a run nobody will watch.
- Debugging a failure whose location is unknown.

## Procedure

### 1. Write the acceptance test before the code

Hamming: before you start, think about "what will be your acceptance test that it is right" and how it will be maintained later. Write the test, and one line on who reruns this in a month.

### 2. Prototype the riskiest inner piece first

Design top-down, then build the one piece most likely to fail end to end on a small slice before filling in the rest. Write the first version in the simplest form, confirm with the domain owner that it solves the right problem, and optimize only a measured hot spot.

### 3. List how errors actually arise here

Design checks for the real error pattern, not for random noise. Hamming's example: people swap adjacent digits, so a check built for independent errors misses it. Use past incidents.

> Novartis list so far. A direction default (wrong tail). Duplicate gene symbols (4,880 in the T22 table). A stand-in dataset mistaken for the asked-for one. An output contract that changed underneath a producer (`submission.csv` vs `policy.py`).

### 4. Put a cheap check at the point of production

Each stage validates what it emits: row counts in and out, key uniqueness, allowed ranges, schema version, and the settings it used. An error caught at the step that made it points at that step.

### 5. Add redundancy to every interface

Named fields, not positions. Units and direction carried in the data, not in someone's head. Restated counts ("56 of 98", not only "57.1%"). A checksum or hash on inputs. Both the gene symbol and a stable id where available.

### 6. Assert invariants on every run

Pick quantities that must hold whatever the answer: hits plus non-hits equals genes, picks per round equals the budget, no gene chosen twice, held-out genes never appear in training, a rank statistic unchanged by flipping the tail.

### 7. Make the pattern of failures locate the fault

Choose checks so that which ones fail tells you where to look. One check per stage boundary beats one check at the end. Make each diagnostic respond to the error and not to the payload.

### 8. Make components report their own later breakage

A check that runs only when someone remembers it is not a check. Wire them into the run so that a component you have stopped watching tells you when it breaks. This is also what lets a non-author maintain it.

### 9. Make the trusted part unreachable, not off-limits by convention

Code under test must be unable to address the answer key, the held-out labels or the grader's internals.

> Novartis example. Only the checked-in `policy.py` runs beside the answer key, because submitted Python next to the labels needs real isolation, not a promise.

### 10. State what each automatic fix assumes

An automatic correction is right only inside its assumption. A single-error corrector turns a double error into a third error. For every auto-fix (dedup, imputation, symbol remapping), write the assumption and add a detect-only check for the case just beyond it.

### 11. Match the retry to where the fault lives

Rerunning fixes transient faults. If a stored input or setting is wrong, rerunning until it passes manufactures a coincidental pass. Decide which it is before retrying.

### 12. A necessary condition passing is not validity

A check that says a valid result could exist does not show this result is valid. Follow it with a direct test of the actual artifact, in the form that will be delivered.

### 13. Design the exit and the edge

Every loop, round protocol and file format gets a defined end case and empty-input case. Test just outside the stated spec and require visible, gradual degradation, not silent garbage.

### 14. For each check, write what a pass still leaves undetected

No check covers everything. Recording the gap stops a green run from being read as proof.

## Output

```
Acceptance test: ...                 Rerun owner: ...
Known error sources here: ...
Per-stage checks (stage: check): ...
Interface redundancy: counts / units / direction / hashes / ids
Invariants asserted every run: ...
Trusted state unreachable from code under test: yes/no (how)
Auto-fixes and their assumptions: ...
What a green run does not show: ...
```
