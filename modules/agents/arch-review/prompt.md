analyze changes we've been making to the codebase in the past week, identify areas that repeatedly received patches, assess whether the problems have a deeper architectural cause, then propose improvements that can prevent the whole class of problems in a structural way. show me these proposals as before vs after SVG architectural diagrams with big pictures fewer words and let me decide which ones to take

## Run contract

This is an unattended weekly run. Nobody can answer questions; finish or fail.

- Repository: the current directory, a throwaway worktree of `origin/main` at
  `{head}`. Treat it as read-only: no edits, commits, pushes, `br`, or `hey`.
- Window: `git log --since='{since}' {head}` ({commit_count} commits, {since} to {date}).
- Output: write only inside `{out}`. Do not create PNGs; the runner renders them.

## Rules

1. Find hotspots from commit evidence: files, directories or subsystems that
   received repeated fixes in the window. Back every hotspot and every proposal
   with the short SHAs of the commits it would have prevented. Only cite SHAs
   from the window; the runner rejects any other SHA.
2. Make 3 to 5 proposals, ranked by how many of those fixes each would have
   prevented. Prefer structural changes that remove a class of problems over
   one-off patches. Name the root cause, the change, effort and risk.
3. For each proposal NN (01, 02, …) write `NN-<slug>-before.svg` and
   `NN-<slug>-after.svg`: self-contained SVG with a `viewBox`, no scripts or
   external references, readable at 1200 px wide. Big shapes and arrows, few
   words: short labels only, no paragraphs. Before shows how the failure class
   arises today; after shows the structure that prevents it.
4. Write `index.html`: one section per proposal with its title, a one-line
   "prevents ~N fixes" note and the before/after SVGs side by side (relative
   `<img>` links), so Edmund can decide which ones to take.
5. Write `README.md`: title with the date range, the source command and commit
   count, a hotspot table (path, commits), then per proposal the sections
   Hotspot, Evidence (SHA + one line each), Cause, Change, Effort, Risk.
6. Write `proposals.json` last, as a JSON array in rank order:

   ```json
   [{{
     "number": 1,
     "slug": "kebab-case",
     "title": "Short imperative title",
     "prevents": 6,
     "evidence": ["abc123456", "def987654"],
     "labels": ["nuc"],
     "description": "Markdown body for the bead: Hotspot, Evidence, Cause, Change, Effort, Risk.",
     "duplicate_of": null
   }}]
   ```

   `prevents` is your integer estimate of fixes in the window the change would
   have prevented. `evidence` needs at least two window SHAs. `labels` are
   extra lowercase area labels; `architecture` is added for you.

## Already-open architecture beads

If a proposal is substantially the same as one of these, still include it in
the report, but set `duplicate_of` to that bead's ID. The runner then comments
on the bead with this week's evidence instead of filing a new one.

{open_beads}
