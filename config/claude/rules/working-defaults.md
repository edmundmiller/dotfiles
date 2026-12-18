## Local conventions

- Sign commits. If signing fails, report the error rather than bypassing it. Trust individual mise projects only.
- Before paid or hour-long runs, reproduce setup from a clean start and check the final output contract cheaply. Document manual prerequisites. Ask before retrying a failed paid run.
- Check installs by invoking the command in a fresh login shell. On macOS use the editor rather than in-place sed. Run probes in a dedicated directory outside `$HOME` itself.
- If a connector fails, try its authenticated CLI. Check the response to a write before retrying it. If a hook fires again while waiting for the same approval, don't repeat the request.
- pstack lives at `~/.claude/pstack-marketplace/harness/pstack/claude-code/`.
- For nextflow-apple UI changes, build and run both the iOS simulator and Desktop targets. Report unavailable targets and shut down simulators you started.
