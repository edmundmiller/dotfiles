---
name: code-review
description: Reviews a PR, branch, commit range or work in progress on request. Checks behavior, project standards and available requirements without changing the repo.
---

Keep reviews read-only unless the user also requests fixes. Use the requested range or the PR's merge base. For local work, inspect staged and unstaged changes plus relevant untracked files. If the scope is ambiguous and the choice changes the review, ask which changes to include.

Check changed behavior against the request, linked issue or available spec, and check applicable repository standards. If a source is missing, state the coverage gap and continue. Leave tracker setup and project configuration alone.

Review small changes directly. For substantial changes with independent questions, use separate reviewers when available for standards and spec coverage. Give each the same comparison and the relevant evidence. Flag duplication, hidden coupling or speculative abstractions when they create a concrete maintenance problem.

Verify findings against the code. Lead with regressions and unmet requirements, citing locations, impact and the smallest fix. Distinguish documented rules from suggestions. For a two-axis review, report Standards and Spec separately. If no issues surface, name any material testing gaps.
