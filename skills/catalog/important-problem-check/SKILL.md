---
name: "important-problem-check"
description: "Use at the start of a research or benchmark task, and whenever a dataset, phenotype, metric or scope is being chosen, to confirm the work targets the owner's real problem and not the convenient one."
---

# Important problem check

Source: Hamming, _The Art of Doing Science and Engineering_, ch. 1, 28, 30. His question to colleagues was: what are the important problems in your field, which are you working on, and if they differ, why? His warning from systems engineering: many solutions solve the wrong problem correctly.

Agents drift toward the convenient problem because it is the one already packaged, already on `main`, or already in a library. This check costs minutes. Skipping it cost the Novartis Frontier run most of a day.

## When to run it

- Before designing anything for a new research engineering task.
- When choosing a dataset, phenotype, split, metric or baseline.
- When a plan was settled by what was available rather than by what was asked.
- Before each deliverable goes to a person.

## Procedure

### 1. Write the problem in the owner's words

Quote the problem owner, not your summary of them. Record three things: what they asked for, what they said is too easy, and what they will look for first.

> Novartis example. The owner said Geneformer gets round 1 right and fails rounds 2 to 4. He called live/dead too easy and asked for aggregation, a reporter, or lipid levels. The problem is the multi-round loop on a hard phenotype, not one-shot prediction.

### 2. Name the convenient version and why it is convenient

State which version you are about to build and what made it attractive. Then apply the test: **would I pick this if it were not already packaged?**

> Novartis example. The grader was built on the Sánchez total-tau screen in a cancer line because it ships inside GeneDisco. Total tau is in the category the owner dismissed. Nobody chose it against the ask. It was simply there.

### 3. Spend one bounded attempt on the important version

Hamming's caveat: a problem is important partly because there is an attack on it. So test for an attack before settling. Give it one concrete check with a time limit: is the data obtainable, is the measurement possible, does a prior result exist?

> Novartis example. The aggregation screen the owner actually wanted (Kampmann T22, iPSC neurons) was assumed unavailable. One lookup on CRISPRbrain found the gene-level table and two retest screens. The "hard" version was a data swap away.

### 4. If you keep a stand-in, label it

A stand-in is fine when it is named as one. Write down:

- what it is and what it stands in for,
- what it cannot be used to claim,
- what would trigger the swap, and what the swap costs.

Then keep the code agnostic so the swap stays cheap. In the Novartis grader the contract is `gene, split, phenotype, <features>`, so the dataset gates what can be claimed, not what can be built.

### 5. Open the door before you design

Hamming observed that people who work with the door closed work hard on slightly the wrong problems. For an agent, the open door is the state other people have already created. Before designing, list:

- open PRs and unmerged branches, not only `main`,
- recent call notes, briefs and whiteboards,
- project memory.

> Novartis example. A plan made from `main` treated the grader design as open. A stack of open PRs had already settled it, and half an afternoon of work duplicated that stack to a contract that was being replaced.

### 6. Check the component against the system

Hamming's first rule of systems engineering is that optimizing components will probably ruin system performance. For each piece of work ask: **does this move the owner's goal, or only improve a part?** Drop or defer what does not.

> Novartis example. Runner isolation looked like the blocker for the demo. The correction from the project owner: we are solving their loop problem, not building something to click around in. Weigh every change by whether it moves the loop forward.

### 7. When blocked, invert the problem

Before declaring the important version infeasible, restate the constraint as a design input. Hamming could not get an acre of programmers, so he had the machine do the programming. Ask what the constraint would be good for.

### 8. Recheck at fixed points

A goal held steadily makes steps add up instead of cancelling. At each milestone and before each deliverable, answer in one line each:

1. What is the important problem here?
2. Is that what I am working on?
3. If not, why, and who agreed to that?

## Further steps from the full-book pass

These come from chapters 1, 21, 23, 25, 28 and 30. Use them after the eight steps above.

### 9. Rank candidates by importance times attack

When there are several problems or datasets to choose from, score each on two things: how much it matters to the owner, and whether there is a concrete way in today. Pick on the product. Keep a short list of important problems with no attack yet, and move at once when a clue arrives that unlocks one.

### 10. Name the fatal point

For the chosen approach, write the single step most likely to kill it in practice. Recheck that one point as evidence arrives instead of tracking everything. Several independent workable routes past it are evidence it will not block you.

> Novartis example. For the aggregation screen the fatal point was whether gene-level scores were obtainable. It was checked first, and it held.

### 11. Let the first working program define the problem, then confirm it

Once the first end-to-end version runs, write in two or three plain sentences what it actually computes. Compare that with the owner's quoted ask and have the owner confirm or correct it before any optimization.

> Novartis example. "It replays a bulk total-tau screen and counts top-5% genes recovered over three batches." Set beside "aggregation, and the loop past round 1", the gap is obvious in one reading.

### 12. Separate possible, likely and desirable

Answer three questions: what is possible, what is likely to happen given the people and constraints, and what is desirable. Act on the gap between likely and desirable. If the likely outcome is that a client reads one headline number without its floor and ceiling, design the deliverable so that is hard to do.

### 13. When stuck, run fixed questions

If I had a solution, what would it look like? What must it involve? Which invariants must it satisfy? How does each assumption enter, and is each one needed? Does a standard method from a neighbouring field already solve this? Log each false start with what it rules out.

### 14. Set a stop rule for redefining the problem

The problem will keep shifting as you learn. Decide in advance when redefinition stops for this deliverable, build the current best version, label it as such, and move on.

## Output

Put this block in the plan or PR description:

```
Problem (owner's words): ...
Building: ...            Stand-in for: ... (or "the real thing")
Cannot claim: ...
Would switch if: ...
Checked before designing: open PRs / branches / notes / memory
```

If you cannot fill in the first line with a quote, stop and find the quote before writing code.
