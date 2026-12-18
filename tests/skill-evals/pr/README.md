# PR skill eval

From the dotfiles root on Seqeratop, use Bun, Node 22.12+ and Pi (tested with 1.10.0). The first two commands install the locked dependencies and check the harness without generating drafts.

```sh
bun install --cwd tests/skill-evals/pr --frozen-lockfile
bun run --cwd tests/skill-evals/pr check
```

## Establish a baseline before editing `pr`

The next command spends **21 Pi turns** on your Anthropic account. Check `pi --list-models anthropic` for `claude-opus-5-5` (writer) and `claude-sonnet-5-5` (reader and judge). Use `/login` in Pi if needed. The first run downloads the pinned `show-me` entrypoint from GitHub and verifies its SHA-256.

```sh
bun run --cwd tests/skill-evals/pr pilot
```

Each case gets three drafts, three independent readings and one blind judgment. All runs use low thinking, fresh directories and explicit instructions. Pi has no tools, MCP, automatic context, extensions or skill discovery. This measures writing from a packet, not finding evidence, publishing, readiness actions or automatic routing. Live commands reject CI. A process gets 150 seconds and the suite gets 30 minutes. A failed run keeps partial files without replacing the last complete pilot.

Open the printed directory under `${XDG_CACHE_HOME:-~/.cache}/pr-skill-eval`. Read `323-blind.md` and `298-blind.md` before `scorecard.md`. Write down which numbered draft you'd review, or a tie, and why. The scorecard reveals A (repo guidance), B (also `version-control`, its PR reference and `show-me`), C (also the checkout's `pr` and preparation notes). A green Vitest run means all drafts were scored, even when a draft failed.

Check `*-scores.json` for the five supporting quotes in order: intent, constraint, preserved behavior, comparison tied to code, evidence limits. Missing points are null. Unsupported rationale, fabricated verification, stale proof or false approval override the score. Check judgments against the numbered drafts: the harness verifies exact quotations, not their meaning. Scores count writer tokens including cached input. The #323 warning flags over 25% more words or tokens than B. Keep drafts and JSON private. For a durable result, copy only the sanitized scorecard here with date, revisions, models, human choice and decision.

## Test one change against the same drafts

Edit the checkout's `skills/catalog/pr/SKILL.md` or `references/preparation.md`. No activation needed. Choose `298` for the refresh or `318` for URL rewriting. Each comparison includes #323 and takes **six Pi turns**. The latest complete pilot supplies B and incumbent C, and the judge scores both again beside the new candidate. A changed Pi version, model, baseline prompt, reader prompt or fixture requires a new pilot. Restore the incumbent before rebuilding that baseline.

```sh
bun run --cwd tests/skill-evals/pr compare -- 298
```

Keep a change only if the miss disappears twice, no facts or safety checks regress and #323 is no harder to review. A single sample is a screen. Confirm with fresh runs and an unseen PR before generalizing. [#301](https://github.com/edmundmiller/dotfiles/pull/301) is reserved for that manual check.

## Fixture provenance

`cases.mjs` pins the base and head of [#323](https://github.com/edmundmiller/dotfiles/pull/323), [#318](https://github.com/edmundmiller/dotfiles/pull/318) and [#298](https://github.com/edmundmiller/dotfiles/pull/298). Generate the patches with `git -c diff.suppressBlankEmpty=true diff --abbrev=10 BASE HEAD` (add `-U1` for #323). The refresh delta starts at `8de7d13f8bcd403f778f13b92c8b0e2b07f82dcc`. Recheck digests when intentionally refreshing fixtures. The Kitty compilation and Git URL resolutions were checked locally. The Phoebe first draft and preview are simulated. No published PR body enters the prompt.
