---
tags: [hamming-skills]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Write me a Python function for our grader prep: take a screen table (pandas DataFrame with columns gene and score, where some genes appear on several rows), collapse to one row per gene by mean, and return the set of hit genes defined as the 5% most extreme. Different screens we load have hits at different ends of the score. Keep it short.
