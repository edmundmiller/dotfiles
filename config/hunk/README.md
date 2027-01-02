# Hunk review extensions

In Rex, run `hunk diff`, select a text file and press `Alt+B` (Option+B on a Mac
configured to send Alt) or choose **Extensions → Toggle diff ribbons**. Press
it again for the normal diff. Each side keeps its own line numbers and spacing
within each hunk. `…` means the line continues in the normal view. Hunk keeps
the raw diff for narrow panes, unsupported patches and unavailable source mappings.

The connector gutter follows [Corey Kaylor’s DiffBandit](https://github.com/CoreyKaylor/diffbandit)
(Apache-2.0). Hunk draws smooth curves when OpenTUI detects Kitty graphics and
uses Unicode blocks elsewhere. Both renderers use the same shortcut and line ranges.

## Jev review ordering

The `jev-priority.ts` Hunk extension uses TypeSafe's Jev model to score changed
files for review priority. It orders consequential behavior changes first,
then implementation, supporting tests/docs, and mechanical changes. This is a
review-order suggestion, not a correctness or security assessment, and does not
reproduce Amp's private ranking algorithm.

The patched Nix package includes this extension alongside `hunk-commit-log`
and [hunk-reviewed](https://github.com/mikeclarke/hunk-reviewed). Press `x`
to review a file, `H` to review a hunk and `U` to undo. Lowercase `h` still
toggles the commit log. Meshify installs the same pinned review extension
with Hunk's extension manager and also accepts `h` without the commit log.

The Nix package also includes `hunk-lens`, which shows the selected split row
as old above new, and `hunk-guide` (`Alt+G`), which reads `.hunk/guide.json`,
`hunk-guide.json` or an explicit `HUNK_GUIDE_FILE`. The wrapper unsets
`HUNK_GUIDE_COMMAND` so Guide cannot launch an external generator.

The Nix wrapper loads an immutable extension directory through Hunk's documented
`--extension` option for review and custom extension commands. Built-ins that
do not load extensions, such as `skill`, `completion`, `extension`, and `session`,
run without package-injected flags. Home Manager installs only the user config, not extension
files. The `hunkdiff` alias uses the same wrapper, including respawned reviews.
These remain user extensions, so `--no-extensions` disables all six and
`--disable-extension jev-priority` disables only ranking. See the
[Hunk extension documentation](https://www.hunk.dev/docs/extend/extensions/).

Resumed reviews use the current invocation's explicit extension paths instead of
saved paths from an older package. Pass any one-off `--extension` paths again
when resuming. Extension enablement is also invocation-scoped: saved master-off
and per-ID settings are ignored. Current user/repository configuration and CLI
flags decide which extensions load. Repeat `--no-extensions` or individual
`--disable-extension` flags when resuming if you still want those extensions off.
Put bootstrap flags before `resume`, for example `hunk --no-extensions resume`.

Jev stays dormant unless you explicitly enable it for the process, with
`TYPESAFE_API_KEY` already supplied through your shell's secret manager:

```sh
HUNK_JEV_PRIORITY=1 hunk diff
```

Without activation, load the repository source directly:

```sh
HUNK_JEV_PRIORITY=1 hunk diff --extension /absolute/path/to/dotfiles/config/hunk/jev-priority.ts
```

This opt-in sends the changed paths, diff statistics, and sampled patches to
`https://api.typesafe.ai/v1/systemone`. Do not enable it for reviews containing
secrets or code you cannot disclose to TypeSafe. Repository config cannot enable
the upload or change its endpoint. It uses TypeSafe directly, not OpenRouter.
`HUNK_JEV_MODEL` optionally selects a Jev version instead of `jev-latest`.

Each load scores all files together in one request. Patches share a 16,000-character
budget, with at most 4,000 characters per file, sampled from both ends and marked
as incomplete. Reviews above 64 files or requests above 64 KB keep their existing
order with a warning. Requests, including response-body reads, time out after two
seconds, leaving headroom before commit navigation's four-second deadline. Slow
scoring falls back to the incoming order rather than delaying navigation. Missing credentials,
API errors, and incomplete scores also preserve the entire incoming order.

The extension overrides sidecar ordering; score ties retain that order. It keeps
the original file objects and IDs, so Hunk retains its navigation and source
loading behavior. Files with the same destination path share their first
occurrence's score, preserving their relative order even across renames.

Within an extension instance, refresh/watch shares the latest attempt when evidence,
model, and credentials are unchanged, including pending requests and failures. A failed attempt warns once;
unchanged refreshes retain their incoming order without another upload. Changing
the evidence, model, or API key permits another attempt. Restart Hunk to retry an
unchanged failed review. The memory-only cache also resets when a session reload
recreates the extension. Returning to a different review can trigger a new request
because only the latest is kept.

Run the behavior tests with `bun test config/hunk/jev-priority.test.ts`.
`hey check config/hunk modules/shell/git overlays/hunk` also runs the deployed
extension compatibility check against the pinned Hunk package.
