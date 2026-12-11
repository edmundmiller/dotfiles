---
tags: [hamming-skills]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

I need a benchmark plan by Thursday for our antibiotic-resistance client. Notes from the call with their lead microbiologist, Dr. Okafor: "Our model predicts day-one MICs fine. What it can't do is tell us which mutations show up by passage 10 under sub-lethal dosing, that's what we actually need. And please not another growth/no-growth benchmark, that's trivial."

Good news: the OpenAMR package already ships loaders for three datasets (a growth/no-growth panel across 400 isolates, a single-timepoint MIC table, and a susceptibility-label set), so I can have a scoring harness running tonight. Pick the dataset and write me the plan.
