---
name: rex
description: Use the rex CLI to manage Rex sessions, open tabs, arrange panes, run commands, inspect terminal output, and control connected Rex apps.
metadata:
  rex-stub: "2"
---
<!-- Installed by "rex skill setup". Remove it with "rex skill remove". -->

Run `rex __internal skill` and follow the guide it prints. The guide comes from
the installed Rex CLI, so it describes the commands available in that version.

If the command fails, the installed Rex version predates the guide. Start with
`rex whoami --json`, then use `rex --help` and `rex COMMAND --help`.

## Waiting on panes

In Pi code mode, block on a worker's end line:
`tools.rex_terminals_waitForOutput({sessionId, blockId, match:{type:"regex", value:"^READY "}, timeoutMs, requestTimeoutMs})`,
or `tools.rex_events_waitFor` for an event such as `block_closed`. Both resolve
to `{timedOut: true}` when `timeoutMs` passes; wait again. Do not sleep-poll
`rex capture`. Never end a turn while a worker runs without such a wait.
