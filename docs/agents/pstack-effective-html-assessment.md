---
purpose: Assess pstack's standalone mirror and Effective HTML against the existing agent setup.
applies_to: Claude Code, Codex, Pi, shared skills, and Plannotator Inbox.
entrypoint: docs/agents/pstack-effective-html-assessment.md
verification: Primary-source inspection only; no runtime capability or quality benchmark.
update_when: Adoption decisions, runtime capabilities, or upstream skill contracts change.
---

# Pstack and Effective HTML assessment

## Recommendation

Keep the existing Cursor-upstream pstack integration. Evaluate useful changes from backnotprop's mirror individually rather than installing a second distribution. Pilot Effective HTML's `html-wireframe` and `html-prototype` for standalone review artifacts. Keep ordinary replies and short explanations in Markdown or the existing `show-me` workflow.

This is an assessment, not authorization to install, change models, publish, or deploy.

## Evidence and limits

Inspected the existing repository configuration, runtime adapters, installed skill instructions, upstream READMEs, the mirror's main workflow and sync policy, and Effective HTML's router and wireframe, prototype, plan, and diagram skills. Local filesystem inspection confirmed managed pstack links for Claude and Pi. It did not prove discovery or behavior in a new Claude or Codex session.

Upstream revisions observed through GitHub:

- backnotprop/pstack: `940b566aa2e4443507342e225640a2c7bc4f0377`.
- plannotator/effective-html: `5ce160a3e76dc1c0f9301f8a1903704ec607636a`.

Both repositories declare MIT licensing and were unarchived at inspection. No representative task benchmark, browser test, installation, or host activation was performed. Upstream quality claims remain instructions and project claims, not measured results here.

## Pstack mirror

The linked repository mirrors Cursor pstack with harness-neutral edits. It is not a new execution engine. Its README documents cross-agent installation, skill dependencies, explicit-only Codex metadata, and community fixes for comment removal and PR watching. Its sync policy preserves mirror changes while importing upstream updates.

### Advantages for this setup

- Shared engineering workflows emphasize reproductions, data modeling, behavior tests, and verification. These fit the existing house rules.
- Harness-neutral mappings and per-skill Codex activation metadata could reduce some local compatibility work.
- The README makes dependencies visible. Individual skills can be selected instead of adopting the entire workflow.
- The PR-watching and comment-preservation fixes are worth checking against the current pinned source before adopting equivalents.

### Costs and risks

- Most core capability is already configured. Claude loads a pinned plugin, Codex has a private bundled entry point, and Pi loads Pistack. Another installation would create competing sources and potential duplicate names.
- Existing adapters deliberately protect shared `tdd`, `teach`, and `unslop`. A wholesale install needs the same collision policy.
- The mirror's poteto-mode explicitly permits certain external actions without asking. That conflicts with the user's authorization rules. Existing stricter authority overrides must remain.
- Model-role instructions and fallback guidance cannot create available models or delegation tools. The current Pi package deliberately provides neither a delegation backend nor a role router.
- Independent panels increase model cost and coordination work where supported. In Pi without delegation, sequential execution cannot honestly claim independent review.
- The mirror adds another source and sync policy to audit. Its generic fallback instructions do not replace the local rules for Nix-owned helper directories, native tools, process supervision, or publication.

### Assignment

- Claude: retain the existing pinned native plugin and scoped authority rules.
- Codex: retain the current collision-avoiding entry point; inspect the mirror's activation metadata as a possible targeted improvement.
- Pi: retain Pistack and its explicit capability limits. Consider the mirror as reference material, not a way to obtain orchestration.
- Cursor: the direct upstream remains the natural source if using its native services.

Sources: [mirror README](https://github.com/backnotprop/pstack/blob/940b566aa2e4443507342e225640a2c7bc4f0377/README.md), [poteto-mode](https://github.com/backnotprop/pstack/blob/940b566aa2e4443507342e225640a2c7bc4f0377/skills/poteto-mode/SKILL.md), [sync policy](https://github.com/backnotprop/pstack/blob/940b566aa2e4443507342e225640a2c7bc4f0377/MIRROR.md). Local evidence: [integration](pstack.md), [Codex adapter](../../skills/overlays/pstack/poteto-mode/SKILL.md), [Pi adapter](../../packages/pistack/PI.md).

## Effective HTML

This is an optional collection of artifact-authoring skills, not a renderer, browser, or orchestration service. Its README explicitly permits using it as reference material without installation.

### Advantages for this setup

- Self-contained HTML with inline CSS and JavaScript fits local Plannotator attachments and avoids a separate application build for each review.
- Wireframes deliberately defer polish, which helps review structure before visual styling biases the decision.
- Prototypes require a bounded credible flow, realistic content, relevant loading/error/empty states, keyboard behavior, and explicit production boundaries.
- Browser checks cover wide and narrow layouts, focus, overflow, controls, and contrast. The prototype skill explicitly requires disclosure when browser tooling is unavailable.
- Subject-specific visual guidance discourages generic dashboards and decorative metrics.
- The specialist names avoid exact collisions with the existing `prototype` and `show-me` skills.

### Costs and risks

- There is substantial overlap with `show-me`, `prototype`, design skills, and existing reporting workflows. Adding every skill increases routing ambiguity without necessarily improving results.
- The existing prototype skill says to skip polish; Effective HTML also supports polished prototypes. Use the former for cheap logic experiments and the latter for interaction or visual review. Do not load both indiscriminately.
- Standalone HTML does not prove integration with the real application's components, APIs, authentication, or performance. Product-integrated prototypes should stay in the product.
- These are written requirements, not enforced accessibility guarantees. Browser verification still needs working tooling and honest reporting of gaps.
- HTML takes longer to generate, inspect, and maintain than a short Markdown answer. Reserve it for decisions where layout or interaction matters.
- The wireframe skill suggests combining variants in one file. Inbox design decisions require one screenshot and an option-specific prototype per choice. The Inbox contract should override that packaging suggestion.
- Self-contained output reduces external dependencies but is not a security sandbox. Do not embed secrets, add unapproved remote assets, or publish artifacts by default.

### Assignment

Start with `html-wireframe` for layout decisions and `html-prototype` for standalone interaction reviews. Treat `design-artifact` as an optional reference. Keep `html-plan`, `html-diagram`, the broad `html` router, and the two communication-oriented skills out of the initial pilot because existing tools already cover much of that work.

If adopted, use a pinned shared-catalog source and selected Claude links through the existing Nix ownership model. Do not run an imperative installer over the managed skill tree. No Pi core patch or new extension is needed merely to supply these instructions.

Sources: [README](https://github.com/plannotator/effective-html/blob/5ce160a3e76dc1c0f9301f8a1903704ec607636a/README.md), [HTML router](https://github.com/plannotator/effective-html/blob/5ce160a3e76dc1c0f9301f8a1903704ec607636a/skills/html/SKILL.md), [wireframe](https://github.com/plannotator/effective-html/blob/5ce160a3e76dc1c0f9301f8a1903704ec607636a/skills/html-wireframe/SKILL.md), [prototype](https://github.com/plannotator/effective-html/blob/5ce160a3e76dc1c0f9301f8a1903704ec607636a/skills/html-prototype/SKILL.md). Local evidence: [skill ownership](../../skills/AGENTS.md), [Plannotator integration](../../modules/agents/plannotator/README.md), installed `~/.agents/skills/show-me/SKILL.md` and `~/.agents/skills/prototype/SKILL.md`.

## Bounded evaluation before adoption

Compare the current workflow with the two Effective HTML specialists on a layout choice and an interactive flow from real work. Judge time to a useful decision, unsupported assumptions, corrective turns, browser failures, keyboard usability, and artifact portability. Require screenshots and option-specific files when asking through Inbox.

For the pstack mirror, compare one difficult bug or refactor against the existing integration. A switch earns consideration only if it reduces compatibility maintenance without weakening authority boundaries, skill-name isolation, or verification honesty. Preference for more skills alone is not enough.
