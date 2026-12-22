# Dotfiles review map

On MacTraitor-Pro with Rex Server 1.1, Pi reporting OSC 7501 and Hunk 0.25, run
`/usr/bin/python3 config/rex/review-map/bridge.py` **from a Pi tool call** in the
dotfiles checkout. It pairs the new block to that Pi pane and foreground PID.
An ordinary shell is not a Pi target. Optional positional arguments are initial
pinned paths; `HUNK_BLOCK` may name a dedicated existing Hunk block by full ID.
Otherwise the first open creates its own watched Hunk tab. The plugin declaration
lives in `config/rex/init.lua`; the Lua and Python files run from this checkout.

**1 Inbox** is the default. It groups local Pi reports from all Rex sessions by
attention needed, then finished, idle and working. The suffix is the pane ID;
`paired` marks the only Pi eligible for Review dispatch. Status events reorder
the list without changing which pane is selected. Use `g` to reconcile titles,
new sessions or missed events. `j` / `k` select, Enter focuses the conversation,
`h` opens its entire Git worktree in a separate watched Hunk tab. It is not a
per-agent patch: agents in the same checkout see the same changes. No comment
submission is bound in Inbox. Stale pane identities require a fresh selection.

**2 Review** retains the original dotfiles scope, Hunk tab and pins.

- `j` / `k` select an area, `d` toggles file navigation, `l` toggles locks.
- `h` opens the selected area or file, `x` toggles a pin, `p` opens all pins.
  Hunk keeps its own watch. Finish open notes before switching its scope.
- Add comments in Hunk, return to the map and press `g` to refresh the tracked
  text diff against HEAD and human notes. `!` marks files and areas with notes.
  Untracked and binary files are not counted. The map is a snapshot, not a daemon.
- With **Pi idle and its editor empty**, `r` submits a review request to that
  Pi via Rex paste + Enter. A draft would also be submitted. The request names
  the session, not the comment text. Pi reads human comments from Hunk directly.
  Unchanged notes are not resent. Sending does not resolve notes: remove them
  in Hunk when satisfied and refresh with `g`. Re-pair if Pi is replaced.

Inspect with `rex block call -b review-map snapshot '{}'`. Run focused checks:

```sh
python3 -m unittest discover -s config/rex/review-map
lua config/rex/review-map/test_inbox.lua
rex config check config/rex/init.lua
hey check config/rex
```
