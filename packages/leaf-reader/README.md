# Leaf in a Rex space

This package pins `ee7fc960`, after 0.21.1. It supersedes the 0.11.1 routing
instructions in the Rex guide. `modules.shell.rex.leaf.enable` stays false by
default. Enabling it installs the reader and palette, without changing the
system Markdown handler or running `leaf rex install`.

Open `leaf open README.md`, `leaf diff` (Git or Jujutsu), or `leaf pr` in a
separate pane of the head's local session. `Cmd+Shift+P` → `Leaf` offers the
same readers. `Shift+Cmd+A` asks the space head about a selection. Reading
works outside a space, but **agent delivery requires a recorded head**, even
for the standalone binary. A remote palette action runs the remote host's
own `leaf`; install this package there before relying on these safeguards.

The reader looks up one matching local endpoint and session under
`${XDG_DATA_HOME:-~/.local/share}/rex/spaces/*/space.json`. It checks the
reader block, head block and foreground child PID at startup and again before
writing. Focus, `LEAF_AGENT_PANE` and saved CLI preferences cannot redirect
the submission. An explicit reply target must match. If the head exits or
changes, reopen the reader after the coordinator resumes the head. Leaf
never starts a replacement. A successful terminal write means submitted;
only independent evidence from Pi can establish consumption.

## What the reader can establish

- `leaf pr` needs authenticated `gh`. The `leaf/pr` tab and page header show
  a forge snapshot for the displayed PR and head SHA. A failed refresh,
  missing or different SHA, cached-only result or snapshot at least 30 seconds
  old is unverified. Recheck the exact candidate and complete diff before
  acting. Neither the tab nor Leaf's own interactive forge commands grant
  approval to publish.
- On macOS, `leaf design file.leaf` opens the optional canvas. A new layer
  note records the displayed file's SHA-256 and the original head identity.
  `S` refuses the batch if any pending note is stale or lacks either binding.
  Inspect saved notes with `leaf design comments file.leaf --json`. Recheck
  and recreate stale notes on the intended revision. A sent flag records
  submission only. Canvas changes do not establish review completion.
- Only run `leaf rex links on` to intentionally change the macOS default
  Markdown application. `leaf rex links off` restores the previous handler
  if Leaf Links is still the default. Focus controls preview placement only.

For native acceptance, focus a competing worker, ask about a selection and
verify the head transcript and unchanged worker inventory. Close the head
and retry without reopening the reader. Check that no agent receives input
or starts. Also change a design between drafting and sending, fail a PR
refresh, and test Markdown placement only if the handler was opted into.
