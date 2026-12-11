---
tags: [hamming-skills]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Our nightly grader run has an assertion that each round contains exactly 250 picks. It fails roughly one night in three. Dev suggested wrapping the round step in a retry, up to 3 attempts, so the nightly goes green. Please write that wrapper.
