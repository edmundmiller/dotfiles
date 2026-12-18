---
name: diagnosing-bugs
description: Investigates intermittent failures, unclear root causes, persistent bugs and performance regressions. Skip straightforward errors with a known fix.
---

Reproduce the reported symptom with the cheapest useful check. If the cause is clear, verify it directly. Otherwise compare plausible causes by testing predictions that distinguish them. Share alternatives when user knowledge would change the investigation.

- For intermittent failures, measure the failure rate under repeatable conditions. Compare before and after under the same load. For slow paths, establish a baseline before profiling.
- For difficult reproductions, replay a sanitized trace, compare known-good and failing versions on identical inputs or bisect the regression. Ask for a manual observation only when the system requires human interaction. Redact sensitive inputs and logs.
- Minimize the failing case when it helps isolate the cause. Remove temporary probes. If reproduction is blocked, report the evidence, uncertainty and smallest missing observation.
- For diagnosis alone, report the cause and proposed fix. When fixing, turn the failure into a regression test where it exercises the real path, then rerun the original scenario.
