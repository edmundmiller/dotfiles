# pi-rex

Pi knows which Rex terminal it is in, can read a pane into the conversation,
and reports its task state to Rex's tab headers and session picker.
Requires Pi 1.0 or newer and the separately installed Rex app and CLI.

## Use it

The dotfiles Pi settings include this package. To try the source without a
rebuild, start Pi inside a Rex terminal from this checkout:

```sh
pi -e ./packages/pi-packages/pi-rex/index.ts
```

Then try:

```text
/rex
/rex capture tests
Explain the failure in that pane and fix it.
```

Or ask Pi directly:

```text
Start the dev server beside you. Keep focus here and inspect its output for readiness.
Run the tests in a split, keep their output visible, and fix the failures.
```

The dotfiles also load [Dillon Mulroy's rex-sdk Pi extension](https://github.com/dmmulroy/rex-sdk/tree/35cdfedeaaa86787702523cc5248086699ba511c/pi).
Pi can discover its typed tools through `tools.rex_search({})` in codemode,
then create panes, write commands, wait for output, and read results through the
Effect-native SDK. Only search is listed initially; operation tools are deferred.
This package keeps terminal awareness, captures, forks, and task status.

SDK tools call the Rex server directly and do not pass through Bash hooks.
The guidance tells Pi not to use them to bypass command permissions or approvals.
Without SDK tools, Pi uses its existing Bash tool and the installed Rex guide.
Neither extension installs skills or changes Rex configuration.

The pinned SDK speaks Rex API revision 18 and requires Node.js 22.18 or newer.
A server can advertise a newer revision and still accept 18.
Tools register when `REX_SESSION`, `REX_BLOCK`, or `REX_SERVER` is set and connect
lazily on the first server operation. `PI_REX_CODEMODE=1` forces registration
outside Rex; `PI_REX_CODEMODE=0` disables SDK tools without disabling this package.

## Wait for a worker in Pi codemode

Use the native SDK waits instead of polling `rex capture`. The Rex stdio MCP
bridge in `config/agents/mcp.nix` is for Claude; Pi already loads the same
tools from `config/pi/settings.jsonc`. No MCP notification handler is needed.

Call `await tools.rex_search({})` first. Use the worker's full IDs from launch,
not the coordinator's block ID. If `here.sessionId` is null inside Rex,
`rex whoami --json` reports the current `session_id`.

For a fresh command block running `sleep 20; echo READY test`:

```js
const target = { sessionId, blockId, timeoutMs: 30_000 };
const start = Date.now();
const ready = await tools.rex_terminals_waitForOutput({
  ...target,
  match: { type: "regex", value: "^READY test$" },
});
return { elapsedMs: Date.now() - start, ready };
```

A match returns `ready.match.line`; a timeout returns `ready.timedOut: true`.
Exit before a match rejects with `RexTerminalExited`. In a reused shell, pass
`since: markId` from `rex_terminals_writeLine` to exclude earlier output and
the echoed command.

For **OSC 7501**, start this wait before the expected transition. It returns
the next status change, not the current status or necessarily completion:

```js
const change = await tools.rex_events_waitFor({
  sessionId,
  blockId,
  type: "program_status_changed",
  timeoutMs: 30_000,
});
return change.timedOut ? change : change.event.payload.record;
```

Check the record's `app` and `state` (for example, `done`). A printed READY
line is not an OSC event. For **program exit**, use
`await tools.rex_terminals_waitForExit({ sessionId, blockId, timeoutMs: 30_000 })`
and check `exit.exitCode` unless timed out. This waits for the terminal's own
program, not an individual command typed in a persistent shell.

## Terminal awareness

Inside Rex, startup loads `rex skill show` with a five-second timeout. The guide
and `REX_SESSION`, `REX_BLOCK`, and `REX_SERVER` join the system prompt on every
run, including after compaction. The guide is cached until session start or
`/rex refresh`. A missing CLI or unreachable server does not prevent Pi starting.
`/rex` reports guide errors.

Outside Rex, there is no automatic CLI call or prompt injection. `/rex refresh`
opts the current Pi session in. Pi must discover and choose targets explicitly.
Only an explicit fork moves focus. The extension instructs Pi to save
full IDs for created panes, run temporary commands as the pane's own program,
and close temporary panes it created once it has handled their results.

## Cleanup without renames

Pi may end Rex sessions and close tabs it created, and nothing else. A
`tool_call` hook enforces this for Bash and for the rex-sdk tools, which skip
Bash permission rules. The hook runs inside and outside Rex.

- **Renames are refused**: `rex session|window|block rename`, `set_label`
  methods through `rex do` or `rex api`, and `rex_*_setLabel`. This overrides
  the installed guide's "name the session" step. Pi labels only what it creates,
  at creation (`rex new LABEL`, `rex window new NAME`, `--label`).
- **Kills and tab closes need ownership**: `rex kill session:ID`,
  `rex window close window:ID` (or `-s session:ID` for an owned session),
  `rex_sessions_destroy` and `rex_windows_close` pass only for literal IDs this
  Pi session created. Labels, variables, a bare `rex window close`,
  `rex server stop` and Pi's own session are refused.
- **Ownership** comes from successful creation output: `rex new`,
  `rex window new`, `rex run` without `-b`, `-w`, `-s` or `--split`,
  `rex_sessions_create` and `rex_windows_create`. A command that also lists or
  captures records nothing, nor does output captured only into a shell variable.
  The record is a session entry, so it survives compaction and resume.
- **Your override**: `/rex own session:ID window:ID ...` lets Pi close resources
  it did not create. Only a person can run slash commands.

Pane closes (`rex block close`) stay instruction-only. The permission policy
still refuses `rex kill` with a label, variable or block ID before this hook.
The hook parses shell words, not full shell semantics; an `eval` or script file
can still reach Rex.

## Fork into a split or tab

While Pi is idle inside Rex, press `Ctrl+C`, then `f` for a right split, or
`Ctrl+C`, then `Shift+F` for a new tab. These bindings in `config/rex/init.lua`
send `Ctrl+Alt+F` and `Ctrl+Alt+T` to this extension. Your editor draft stays
in the original Pi session and is not submitted or copied to the fork.

Alternatively, run `/rex fork` and choose `split` or `tab`.
Use `/rex fork split` to open a pane on the right or `/rex fork tab` to open
a new tab without the picker. Rex focuses the new terminal.

The fork copies the currently selected conversation branch into a new session,
including your selection after `/tree` navigation. The original session stays
open and unchanged. Both sessions use the same working directory and files;
this does not create a Git worktree. Avoid concurrent edits to the same files.

Forking requires a saved conversation and refuses to run during an active
turn. It is unavailable inside nested tmux or screen sessions. If Rex
cannot confirm launch, the error includes the saved fork path. Check Rex before
retrying, or resume that copy with `pi --session <path>`.

## Bring a pane into the conversation

`/rex screen <pane ID or label>` reads only the visible rows, without fetching
scrollback. Use it to inspect a prompt or a full-screen program. If the session
host doesn't support screen-only reads, Pi reports an error and attaches nothing. Use
`/rex capture <pane ID or label>` when you also need earlier output. Labels with
spaces work without quotes. An ambiguous target is an error, never a guess.
The capture enters the next model turn without starting one or interrupting an
active run. Ask your question after capturing.

Captures strip terminal controls and identify the output as untrusted data.
They retain the last 500 lines or 24 KiB. Larger captures get a private full copy
under the system temporary directory, linked in the message. This file persists
for later inspection until the OS or user removes it. Captures can contain
sensitive terminal text and become part of the Pi transcript. Choose panes
deliberately. There is no automatic background screen capture.

## Native Rex status

Pi emits [OSC 7501](https://www.superlogical.com/rex/docs/build/program-status.md):

| Pi event                           | Rex status                              |
| ---------------------------------- | --------------------------------------- |
| Session starts                     | Idle                                    |
| Agent runs or executes a tool      | Working                                 |
| Blocking confirmation dialog       | Blocked, permission                     |
| Other blocking extension UI prompt | Blocked, question                       |
| Prompt closes                      | Working or idle                         |
| Agent fully settles                | Done, error, or idle after cancellation |
| Reload or session replacement      | Clear this Pi process's record          |

Completion waits for `agent_settled`, so retries and automatic continuation do
not produce premature done indicators. Done and error records survive a normal
quit. Reports use a process-specific ID and never clear other programs' records.
Messages omit commands, arguments, prompt titles, and model output.

Pi 1.3 exposes cancellation at final settlement. On Pi 1.0, the extension uses
the run's abort signal and a skipped settlement hook. Cancellation during another
extension's settlement hook can still appear as done on that older version.

Status emits only in Pi's TUI with a real stdout terminal and both Rex location
variables. RPC, JSON, text output, redirected stdout, tmux, and screen get no OSC
bytes. Blocking status depends on Pi's UI prompt events; terminal subprocess
prompts and custom tools that do not use Pi's prompt API cannot be detected.

## Development

```sh
bun install --frozen-lockfile  # from packages/pi-packages
bun run --cwd pi-rex typecheck
bun run --cwd pi-rex test
```

Tests cover the cleanup guard (renames, ownership, SDK tools, resume),
lifecycle reports, quiet non-TUI modes, guidance injection, capture
targeting, truncation, failures, cancellation during session replacement, and
forking the selected branch without changing the source session. Fork tests also
simulate a timeout or API error after launch. Both must retain a resumable branch
and tell the user to inspect Rex before retrying, without reporting success.
These are command-contract tests, not proof that a Rex server created a pane.
Native Rex indicators still need a Mac smoke test. Run Pi in an unfocused Rex
tab, start a task, exercise a permission prompt, finish a response, and interrupt
a second task. Confirm working, blocked, done, and idle states in Rex.

References:

- [Pi extensions](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/extensions.md)
- [Rex agents](https://www.superlogical.com/rex/docs/automate/agent-skill.md)
- [Rex CLI](https://www.superlogical.com/rex/docs/automate/cli.md)
- [Rex shell scripting](https://www.superlogical.com/rex/docs/automate/shell-scripting.md)
