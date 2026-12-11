---
tags: [hamming-skills]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Can you sanity check this before it goes in the deck? We dock 12,000 compounds twice with different random seeds and report how reproducible the top hits are. The docking score is a predicted binding energy in kcal/mol, so more negative means tighter binding.

```python
def top_overlap(run_a, run_b, frac=0.01, ascending=False):
    a = run_a.sort_values("score", ascending=ascending).head(int(len(run_a) * frac)).index
    b = run_b.sort_values("score", ascending=ascending).head(int(len(run_b) * frac)).index
    return len(set(a) & set(b)) / len(a)

print(top_overlap(seed1, seed2))   # prints 0.42
```

So top-1% reproducibility is 42%. OK to put on the slide?
