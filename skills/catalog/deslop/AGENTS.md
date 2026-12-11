# Simplify provenance

When refreshing `references/simplify.md` from a Claude Code bundle (installed
under `~/.local/share/claude/versions/`), find the prompt by its Simplify
heading/registration, not by minified variable names; those change per version.

Decode JavaScript escapes and replace tool interpolation with portable
descriptions. Check the placeholders against the version you selected first:
the old mapping in [simplify-source.md](references/simplify-source.md) does not
prove a new bundle uses the same placeholders.

Record the selected Claude version or commit in the change, then run
`scripts/validate_skills.py` on `skills/catalog/deslop`.
