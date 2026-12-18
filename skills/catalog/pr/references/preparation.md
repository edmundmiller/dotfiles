# Conditional PR preparation

Read only the section needed for the claim. These notes support `pr`; they do not add a mandatory review report or authorize implementation, infrastructure, or publication.

## Example: show why the obvious fix failed

Illustrative PR excerpt, using a fictional search UI:

### Keep search results matched to the current query

Typing “cat” and then “cats” could leave the search box showing “cats” above results for “cat”. Debouncing reduced requests, but two searches could still finish out of order.

| Event                | Before             | After       |
| -------------------- | ------------------ | ----------- |
| “cats” returns first | Show “cats”        | Show “cats” |
| “cat” returns late   | Replace with “cat” | Keep “cats” |

Only the latest request can update results. Compare request IDs rather than query text because a person can type “cat”, switch to “cats”, then return to “cat”. The first and third searches have identical text but different results.

To check the rule, hold the first response until the third finishes, then release it. The third result should remain visible. This example describes the expected outcome; it reports no executed test.

## Evidence must match the claim

Keep the revision, inputs, command or interaction, observed result, and limitation available for consequential claims. The PR needs the result and an accessible reproduction or evidence link, not the working log.

- For a defect, compare the same scenario at base and head when feasible. If the old revision cannot run, disclose that limit; do not invent a historical failure.
- For new behavior, use its acceptance checks. For a refactor, check the behavior that must remain. Neither requires a fabricated failing historical test.
- For a CLI, backend, data, or performance claim, show actual outputs, assertions, data changes, or measured comparisons. Read assertions before claiming what a test proves; its name is insufficient.
- Keep spec conclusions, standards checks, implementer checks, and independent review distinct. An absent review is not approval. Use `proving-changes` when available for a requested end-to-end proof, not as a compulsory step for every PR.

## Show UI changes comparably

Use actual base/head builds or revision-matched previews with comparable data, viewport, and state. Include the affected non-default states or widths that matter, not a generic screenshot inventory. Inspect every capture; label skipped or failed coverage.

Let fonts and assets load, settle animation, and control changing data. Existing visual-diff tooling can add a crop or highlight for subtle changes; disclose masks or unstable regions. Zero changed pixels does not prove unchanged behavior or accessibility.

Use a screenshot for appearance and a short exercised recording when motion or interaction is the claim. Keep labels readable and the written explanation sufficient without audio. A caption or numerical overlay is a claim, not the underlying measurement.

## Add a walkthrough only when it earns its cost

Use the existing `show-me` workflow for the smallest explanation. For a cross-service flow, state ownership and per-event state changes can explain what prose obscures. Link the relevant source at the described revision. Distinguish real code from illustrative pseudocode.

Link an existing accessible component preview when it saves reviewers setup. Identify its revision and mocked behavior; verify access. Creating a prototype or narrated animation requires that work to be requested or already in scope. Do not install a media pipeline or deploy a preview to complete a description.

A prototype or animatic explains the proposed behavior. Link execution evidence separately. Put secondary detail in a labeled expandable section only when the host supports it; keep the purpose, primary comparison, risk, proof gaps, and reviewer decision visible.

## Explain recovery from effects

For migrations, compatibility changes, or external side effects, name the rollout order, recovery action, and the point after which rollback is insufficient. A flag can stop new writes without undoing stored data; an email cannot be unsent. Mark an unknown recovery path as unknown. Do not turn a risk label into a merge recommendation.

## Publish only with authority

When GitHub's PR Artifacts preview is enabled and supported tooling is available, prefer a task-owned Markdown or self-contained HTML PR artifact for a substantial evidence report rather than another timeline comment. Keep the purpose, risks, and evidence gaps visible in the PR body, with a link to the report. GitHub PR artifacts are distinct from Amp artifacts and Actions build artifacts.

Associate the report explicitly with the tested full commit SHA. With `gh pr-artifact`, use `--commit` rather than its current-head default. Update the same task-owned artifact name, and verify the published revision, content, and attachment access. Do not associate stale evidence with a newer head. If the preview or tooling is unavailable, return the draft or an accessible existing link; do not enable features, install an extension, or configure a server merely to prepare a description. Consult [GitHub's artifact reference](https://docs.github.com/en/pull-requests/reference/pull-request-artifacts) for current publishing options.

For an authorized body update, reread the live body immediately before editing, preserve human and concurrent changes, then verify the result and attachment access. An uncertain write outcome requires inspecting live state before retrying.

Use `github-cli-media` when available for authorized uploads. Inspect media for secrets and private data first; a local file or private artifact may be inaccessible to reviewers. If evidence is in a comment, update the identified task-owned comment rather than posting duplicates. Preserve human content and leave human review threads untouched.
