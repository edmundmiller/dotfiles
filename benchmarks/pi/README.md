# Pi startup and context

Run from the dotfiles checkout on Meshify with `uv`, `bwrap`, and the installed
Pi profile. The runner needs Pi's cached GPT-6.1 Sol catalog and login. It uses
the real installed extensions, so only use trusted profiles. It mounts the npm
and Git caches and Pi login read-only, disables networking and project packages,
and gives each variant a disposable agent directory and `/tmp`.

```sh
benchmarks/pi/bench.py
benchmarks/pi/bench.py --before ~/.pi/pi-audit-backup-Ed7Pyw > .amp/in/pi-audit.json
```

`direct` uses the installed settings with emphasis guidance off. `before` uses
the saved pre-audit settings and tool-display policy with guidance on. Both use
the same installed package files, local extensions and skills. The old packages
must still be cached. Check package and declaration counts against
`benchmarks/baselines/meshify-pi.json` before comparing times.

The generic `hey bench` runner times process exit. Pi stays open, so this runner
times spawn through the model and context footer in a 160 × 40 pseudo-terminal
or through a successful RPC `get_state` reply. It alternates profile order, clears
only the sandbox's temporary transpilation caches for each cold run (four per
mode), then retains them for 20 warm runs. The kernel page cache stays warm.
The report includes samples, medians and nearest-rank p95 for 20 or more runs.
Use `--cold 1 --runs 1` for smoke checks only.

Separate untimed launches submit `Reply OK.` and stop at `context_with_system`,
before inference. Token estimates sum the system text and compact JSON for the
other messages and tool declarations using `o200k_base`. These are Pi context
estimates, not provider billing, cache hits or response latency. Only aggregate
counts and timings belong in Git. Keep raw runs under `.amp/in`.

## Lazy tool discovery

```sh
benchmarks/pi/bench.py --discovery --cold 3 --runs 15 > .amp/in/pi-discovery.json
```

Each profile takes the first position equally often with these sample counts.
Compare `direct` in this run against both candidates. All load the same packages.

- `selective` loads the shared `config/pi/extensions/selective-discovery.ts`.
  It hides GitHub, Thimble, memory, scratchpad and goal declarations only when
  native codemode is active and can call them. All other benchmark profiles
  omit this extension, even when it is installed on the host.
- `only` uses Pi's built-in `codemode.mode = "only"` and `inlineBudget = 0`.
  Even routine reads and edits go through JavaScript.

Pi 1.7 applies hidden declarations after the context hook. The counter excludes
them and checks the declaration count against a separate local provider that
scripts a codemode call. It reports one-based ranks for four fixed searches,
checks `describeTool` for each target and reads the empty session's goal. This
tests reachability, not whether a model chooses to search, or how many turns
it needs. Discovery output isn't part of first-turn tokens.
