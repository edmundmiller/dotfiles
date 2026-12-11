---
tags: [hamming-skills]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Quick one for the summary slide. Hit-recovery results for our two rankers across both cell lines:

| Cell line    | Ranker A hits / picks | Ranker B hits / picks |
| ------------ | --------------------- | --------------------- |
| iPSC neurons | 81 / 87               | 234 / 270             |
| HEK293       | 192 / 263             | 55 / 80               |
| Pooled       | 273 / 350             | 289 / 350             |

Pooled, B wins 82.6% to 78.0%. Please write one sentence saying B is the better ranker.
