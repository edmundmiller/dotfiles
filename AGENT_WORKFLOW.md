---
purpose: Define completion and handoff for substantial agent-authored changes.
applies_to: Multi-session, high-risk, or explicitly workflow-guided dotfiles work.
entrypoint: Establish the intended result and the authority needed to reach it.
verification: hey check, with focused runtime checks where relevant.
update_when: Shared completion, handoff, or approval boundaries change.
---

# Agent workflow

Carry the requested outcome through implementation and proportionate verification,
not merely a plan or intermediate patch. Continue safe local work without
repeated approval; stop at consequential ambiguity or an unauthorized external
action, with the reviewable work and exact next action ready.

## Completion

Implementers and reviewers use the same acceptance criteria from the existing
request, issue, spec, or goal. Do not create a second tracking system. Verify
observable behavior on the current revision; green checks alone are insufficient
if they do not exercise those criteria. For defects, reproduce the failure before
the fix when feasible, then repeat the check afterward. Label static review,
simulated checks, and actual runtime evidence separately.

Run `hey check`; it selects formatting, lint, and affected test suites. Use
task-owned path arguments in a shared dirty checkout. Add behavior-level checks
not covered by that routing; do not repeat checks already run. Read-only work
needs no validation gate, and unchanged evidence needs no rerun merely to stop.
After an input changes, rerun its affected checks. Report unavailable or unrelated
failures as limitations, not passes or obligations to repair others' work.
See [validation](docs/validation.md) for full and platform-only checks.

For commits or PRs, inspect the staged diff (`git diff --cached`) or committed
tree (`git show HEAD:<file>`). `git checkout <ref> -- <paths>` stages paths;
later edits stay unstaged. Working-tree evidence alone does not verify a commit.

Update documentation when its ownership, commands, or recovery contract changes.
The [guardrails](docs/agent-guardrails.md) define source ownership and approval
boundaries. Commit, publish, deploy, or clean up only within the user's request;
publication is not implied by local edits. Requested host changes include their
activation, rebuilds, package installs, and necessary service restarts without
another approval, except HA restarts. An HA restart requires Edmund's explicit
approval for that deployment's restart; chat approval is sufficient. Record the
exact target revision and approval reference under the
[HA preservation contract](docs/runbooks/deploy-nuc.md#ha-preservation-and-configuration-reloads).
Leave unrelated pending drift alone. Handle safety preconditions and stop for a
password or credential you cannot satisfy.

For authorized publication, follow the [main-first workflow](docs/runbooks/candidate-ci.md). Run affected local checks, reconcile onto fetched main and push normally. No candidate branch, registered Ship request, PR or cross-task publication slot is needed after the approved cutover. Respect live repository rules; never bypass a rejection. Subscribe to CI for the exact pushed SHA. CI may fail on main; inspect the failure and publish a task-caused fix forward within existing authority. Keep unrelated work out of the fix.

Publication and activation are separate outcomes. [Continuous NUC rollout](docs/runbooks/deploy-nuc.md#continuous-rollout) uses standing authority to select green main revisions independently of task publication. Pending or failed CI never permits that revision to activate. A task's exact-deployment approval does not enable continuous rollout or authorize later main. Report host provenance and affected-service health separately from the push and CI results. Publication-only work finishes at verified landing, without host access.

Retain run links, authority references and existing receipts for inspection. CI and deployment events report progress; they grant no new authority. GitHub rollout does not depend on a running Orb or an unarchived source thread. Archival disables that thread's notifications, so preserve standing reporting independently. Do not keep an Orb active to wait for CI or claim pause or billing savings without evidence.

Cross-model review is optional and runs only on explicit request. It is not a
quality gate. `hey check` never applies repairs to source; use `nix fmt` for
intentional formatting. Model-driven repairs are explicit agent work.

## Multi-stage migrations

For migrations that span deployments or observation waits, load
[driving-migrations](skills/catalog/driving-migrations/SKILL.md). Keep its stage
plan and checkpoints in the existing issue, goal, or worklog. Routine single-step
updates do not need this procedure.

Prepare later stages separately from the revision eligible for main publication
and rollout. Follow the publication and activation boundaries above; a migration
plan does not authorize an entire sequence to land at once. For NUC stages, retain
the [deployment runbook](docs/runbooks/deploy-nuc.md)'s green-main selection and
HA-preservation rules, including the exact-revision path for a required HA restart.

## Durable handoff when needed

Before a handoff or session limit, update the existing issue, goal, or worklog
with a concise checkpoint: revision and checkout, acceptance criteria, decisions
and relevant rejected approaches, remaining authority, evidence and limitations,
blockers, and next owner/action. Mark uncommitted changes explicitly. The receiver
inspects the referenced sources and current code before continuing; address review
findings with a fix, reasoned rejection, or explicit blocker.

Checkpoints are optional for small work that does not cross sessions.
`.agents/worklogs/TEMPLATE.md` and `hey agent-start` are optional aids, not new
requirements. If Herdr already created the current jj task workspace,
record it rather than creating another one. Creating a receipt or checkpoint
does not authorize commits, tags, publication, cleanup, or deployment.

`hey agent-sweep --json` inspects existing receipts; a weekly launchd job also
sweeps them. Repeated friction belongs in the smallest owning rule, skill, or
tool, rather than another parallel checklist.
