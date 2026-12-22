# Dotfiles review map

On MacTraitor-Pro with Rex Server 1.1, Pi reporting OSC 7501 and Hunk 0.25, run
`/usr/bin/python3 config/rex/review-map/bridge.py` **from a Pi tool call** in the
dotfiles checkout. It pairs the new block to that Pi pane and foreground PID.
An ordinary shell is not a Pi target. Optional positional arguments are initial
pinned paths; `HUNK_BLOCK` may name a dedicated existing Hunk block by full ID.
Otherwise the first open creates its own watched Hunk tab. The plugin declaration
lives in `config/rex/init.lua`; the Lua and Python files run from this checkout.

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
rex config check config/rex/init.lua
hey check config/rex
```
