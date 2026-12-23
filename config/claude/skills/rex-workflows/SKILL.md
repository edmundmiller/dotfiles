---
name: rex-workflows
description: Launches and monitors Claude Code dynamic workflows in Rex panes. Use when asked to run a workflow (saved /<name>, ultracode, /deep-research) in a Rex pane, from a phone, or detached from this session.
---

# Workflows in Rex panes

A **dynamic workflow** is a JS script whose runtime fans out subagents; its
progress lives in the owning Claude session's `/workflows` view, not in yours.
To run one detached, give it its own Claude session in a Rex pane, then watch
that pane. Run `rex __internal skill` once for the general Rex guide.

Saved workflows live in `~/.claude/workflows/` (dotfiles-managed:
`config/claude/workflows/`) and `.claude/workflows/` per project. List them with
`ls ~/.claude/workflows .claude/workflows 2>/dev/null`.

## Launch

1. Pick the session: reuse the current one (`rex whoami --json`), never a new
   session per run. Record the returned block ID in your ledger.
2. Start Claude in a pane at the target repo, without stealing focus:
   - Interactive, phone-watchable (preferred):
     `rex split --focus=false --split=below -- claude` (add `--effort ultracode`
     when every task should become a workflow), then
     `rex send -b BLOCK '/research-verify <question>'` and `rex send-key -b BLOCK enter`.
     A first launch may show an approval prompt; answer with `rex send-key`.
   - Headless, ends on its own: `rex run --focus=false --keep-open -- claude -p '/repo-audit security'`.
     The `ultracode` keyword is ignored in `-p` prompts; name a saved workflow
     instead. `Workflow(research-verify)` and `Workflow(repo-audit)` are
     pre-allowed; other workflows need auto mode or an allow rule.

## Watch

- Block on the pane, not on sleeps: `rex wait BLOCK` for headless runs; in Pi
  code mode use `tools.rex_terminals_waitForOutput` on the final report text.
- Check progress with `rex capture -b BLOCK --trim | tail -40`. For the phase
  view, `rex send -b BLOCK '/workflows'` then `rex send-key -b BLOCK enter`;
  `Esc` backs out, `p` pauses or resumes, `x` stops.
- The run belongs to that Claude session: closing the pane or exiting Claude
  stops it. Resume with `claude --resume` there and ask it to relaunch.

## Finish

Save the final report (capture or ask the pane's Claude to write it to a file),
then close only blocks you created, once their run is done. Leave interactive
panes the user is watching open.

## Size

`workflowSizeGuideline` in `config/claude/settings.json` is advice for scripts
Claude writes, not a cap (runtime: 16 concurrent, 1000 agents per run). Saved
workflows set their own fan-out; pass `args` such as `{ angles: 3 }` or
`{ areas: 4, paths: ["modules/"] }` to shrink a run.
