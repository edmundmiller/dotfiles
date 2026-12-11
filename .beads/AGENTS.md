# Beads

Use `br` for issue-state changes; do not hand-edit `issues.jsonl` while the CLI
can represent the change. Inspect the resulting JSONL diff before committing it.

Close with a reason only after acceptance criteria are met and the work is
landed. Herdr downstream patch beads stay open until the patch is removed and
the package is verified without it; see [README.md](README.md).
