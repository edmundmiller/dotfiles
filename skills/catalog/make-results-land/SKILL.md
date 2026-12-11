---
name: make-results-land
description: Use when writing up or presenting a result, benchmark or recommendation to a client, reviewer or skeptical audience, so the claim is clear, survives objection, and others can build on it.
---

# Make results land

Source: Hamming, _The Art of Doing Science and Engineering_, ch. 30 (You and your research), with ch. 3, 5, 10, 19, 24 and 28. Hamming held that good ideas do not win automatically: "you must learn to sell your ideas, not by propaganda, but by force of clear presentation." Many a good idea had to be rediscovered because it was badly presented the first time.

The tone this skill aims for is firm on evidence and considerate of the audience. It does not soften findings. It removes the reasons a fair reader would have to resist them.

## When to run it

- Drafting a results page, README, slide, summary or client note.
- Preparing for a review with people who have reason to doubt.
- Handing work to someone who must continue it.

## Procedure

### 1. Ask what the work actually demonstrates

Midway through a computation Hamming realized he was not just producing answers. He was showing that a digital machine could beat analog ones on their own ground, and that the method would be picked over by people looking to object. He cleaned up the method before continuing. Write one sentence: beyond the numbers, what does this show?

> Novartis example. The demonstration is not "our model scores X". It is "here is a loop, scored honestly against baselines and a noise ceiling, that a team can reshape around its own data".

### 2. Name the reader and what they expect to hear

Words are tuned to the receiver. Write who is reading, what they already believe, and what they will look for first.

> Novartis example. The problem owner looks first for whether winning arms used Geneformer. The data and digital group expects to say "that is not novel, I can do that". Rigour and scoring answer them. Features do not.

### 3. Assume a reader motivated to object

Find the ugliest ad hoc step in the method and fix or flag it before they find it. Put the floor and ceiling beside every score. State the limitation yourself. A weakness you name costs little. One they find costs the room.

### 4. Say exactly what each number measures

In Hamming's spaceflight story a reliability figure described the simulation, and the director thought it described the flight. For each headline number write what it is a measure of, and confirm the decision-maker reads it that way. Mark which statements are measured and which are interpretation.

### 5. Report "consistent with" until a discriminating test is run

A model that fits is not thereby the mechanism. If another explanation predicts the same observations, say so and name the measurement that would separate them.

### 6. Where a point prediction is not defensible, give scenarios

Offer a small set of projections with ranges and say plainly that is what they are.

### 7. Translate into the reader's scale and terms

Restate numbers outside the reader's experience in a familiar comparison. Ask the domain owner which forms, units and variables are natural in their field and present results that way, so the result can spark insight on their side.

### 8. Use a toy case that removes detail without distorting

For a complex decision, one small worked example that keeps the constraint that shaped the answer. Explain the general result through the special case, and say you did so.

### 9. Do not force an early no

Hamming: once a boss says no it is very hard to get a different decision. When a proposal may be refused, do not ask for a yes or no yet. Bring a small working demonstration or a cost comparison and let the reader reach the conclusion.

### 10. Frame the tool as extending what the team can do

Aim at what the experts cannot already do, not at replacing what they do well. Hamming answered years of covert resistance to computers the same way each time: he was interested in what the team of person and machine could do together.

### 11. Prepare a second phrasing

When a point does not land, repeating it louder fails. Have the same point ready in different words, and ask the receiver to say it back.

### 12. Restate the work in its basic form, without inflating it

After finishing, rewrite the result from the reader's viewpoint, not along the path you took. Presenting it in its fundamental form may show it applies more widely. Do not give it false importance.

### 13. Hand it over so others can build on it

"Do your job in such a fashion that others can build on top of it." A second person can run it from the README, dependencies are pinned, there is a named owner, and nothing depends on the author being present. Every delivery states what was learned about the problem that was not known at the start.

### 14. Critique before sending

Read the draft as you would someone else's presentation. Note what worked and what did not, and get one outside view.

## Output

Before sending, fill this in:

```
What this demonstrates (one sentence): ...
Reader: ...        They expect: ...        They look first for: ...
Strongest objection: ...                    Answered by: ...
Each headline number is a measure of: ...
Measured vs interpreted: marked (yes/no)
Alternative explanation and the test that separates it: ...
Toy case: ...      Second phrasing: ...
Runnable by someone else from the README: yes/no
Learned about the problem: ...
```
