# gh-dash keybindings

Template variables: PRs have `.RepoName`, `.RepoPath`, `.PrNumber`,
`.HeadRefName`; issues have `.RepoName`, `.RepoPath`, `.IssueNumber`. There is
no `.Url` or `builtin: "open"`. Open a quoted URL from a custom command, as the
existing `/pull/{{.PrNumber}}` and `/issues/{{.IssueNumber}}` bindings do
([reference](https://gh-dash.dev/configuration/keybindings)).

Run `hey check config/gh-dash modules/shell/git` after changing templates or
their deployment wiring. Triggering a binding is a live side effect, not a
config check.
