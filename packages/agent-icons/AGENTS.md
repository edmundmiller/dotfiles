# Agent icons

Codepoints in `build-font.py` are a contract with Ghostty's
`font-codepoint-map`, which lives outside this package. Do not renumber them;
when adding an icon, update the Ghostty mapping too. A successful font build
does not prove Ghostty uses the same codepoint, so inspect the mapping.

Preserve attribution and licensing when adding assets: Amp and OpenCode
logos come from their brand kits, not CC0 sources, despite `meta.license`.

Run `hey check packages/agent-icons` after SVG, codepoint, or packaging changes.
