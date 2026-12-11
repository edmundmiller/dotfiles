# Jujutsu integration

`format_short_id(id)` accepts a ChangeId, not a Commit; use `.shortest()` on it,
not `.change_id()`. Avoid redefining upstream aliases with incompatible
signatures.

Bookmark auto-tracking uses `remotes.origin.auto-track-bookmarks`, not the
deprecated `git.auto-local-bookmark`.

Run `hey check modules/shell/jj config/jj` for templates and module wiring.
Exercise aliases that rewrite revisions or bookmarks in a disposable jj
repository, not this checkout.
