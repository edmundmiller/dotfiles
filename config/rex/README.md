# Rex

`init.lua` uses the `Ctrl+C` prefix and Ghostty resize shortcuts.
`modules.shell.rex.enable` deploys it to `~/.config/rex/init.lua` on both Macs.
Install the Rex beta app separately. `env.zsh` adds the bundled CLI to `PATH`
from `/Applications` or `~/Applications`, so shells and tools launched from them
(including Pi's Rex extension) can run `rex`. Ghostty startup is unchanged.
On macOS, new Rex shells use `neorex` for `EDITOR`, `VISUAL`, `v` and `vim`.
Run `nvim` explicitly for ordinary Neovim. `neorex` runs Neovim headless
and opens `:split` and `:vsplit` as Rex panes. Editor-wide
popups such as pickers and which-key open in floating Rex panes. Completion menus
and cursor-relative popups stay inside their parent pane.

In `neorex`, use the Rex palette for project files (`Space Space`), files in the
current directory (`Space ff`), all buffers (`Space bB`), grep (`Space sg`),
diagnostics (`Space sd`) and LSP references (`grr`). Grep takes the full query
before showing results. `:checkhealth neorex` checks the Rex connection.
Regular `nvim` keeps Telescope.

## Git changes

On Rex Server 1.1.0-preview.4 or newer, press `Ctrl+C`, then `g` in a
terminal to open Git changes on the right. To choose a checkout explicitly,
run `rex do git_changes path=/absolute/path` inside a Rex terminal.

- `j`/`k` or `]`/`[` select a changed path. `M` includes renames, `A` means
  added, `D` deleted and `?` untracked. `J`/`K` scroll the patch.
- `b` switches between the merge base with main or master (including origin
  fallbacks) and `HEAD`. `r` refreshes the snapshot.
- Enter opens the selected file through Rex's `open.handlers` (normally the
  viewer). Deleted files are diff-only. `f` opens Rex's full file browser.
- `W` lists worktrees and the strongest agent status in each, in priority
  order: working, blocked, error, done, idle. A unique winner is preselected;
  ties keep the current checkout. Enter switches this block only. `W` cancels.

## BYPANE for Pi

The Rex module enables `modules.shell.bypane`; the NUC enables it explicitly
for its remote Rex server. Nix pins the CLI and Node 24, links the matching
upstream skill into Pi, and registers `bypane mcp` with Pi's native MCP support
through codemode. Other agents receive no BYPANE registration.

Start Pi inside a Rex pane on either Mac or the NUC. Ask it to show a plan,
review a file, compare a table, or build interactive controls in BYPANE. The
companion opens to the right without taking focus. Comments and submissions
return to Pi's composer without sending the prompt automatically. `pi mcp list`
shows the server; `bypane --demo` opens the upstream demo.

`modules/shell/bypane.nix` owns the layout and disables automatic Activity
opening. Pi can still send activity milestones explicitly. No lifecycle hooks
or extra Pi extension are installed. Do not run `bypane setup`, `skill setup`,
`mcp setup`, or `hooks setup`, or ask BYPANE to save configuration changes.
Those commands write files managed here. Change the Nix module and rebuild
instead. Disabling `modules.shell.bypane.enable` removes the managed package,
configuration, skill, and MCP registration on activation.

## Rex Spaces MVP

`space.lua` runs in Rex's embedded Lua runtime and starts one persistent Pi head
conversation in a Rex session. Tell the head a goal; it delegates bounded jobs
into visible background tabs, waits for
their reports, and returns a combined answer. It uses the installed Pi and its
configured model, authentication, extensions, permissions, and repository guidance.
Pi Intercom supplies live worker-to-head questions through an automatically started
local broker. No additional model key, global Pi settings change, or rebuild is needed.

Keep the Mac fully awake during jobs. On a laptop, open the lid or use supported
powered clamshell mode with an external display. `new`, `open`, and `delegate`
reject a closed lid when macOS reports that it causes sleep, before creating state
or tabs. A closed lid in supported docked mode is allowed. This check does not
change power settings or prevent later manual sleep or closing the lid.
An incoming Intercom question wakes an idle agent, not a sleeping Mac. Time spent
asleep can break model connections and exhaust the ten-minute ask timeout.

Install the pinned Intercom package once on the Mac running Rex. This prefix is
private runtime data, not Pi's global package configuration:

```sh
npm install --prefix "${XDG_DATA_HOME:-$HOME/.local/share}/rex/space-intercom" \
  --legacy-peer-deps --no-audit --no-fund --save-exact pi-intercom@0.18.1
```

Then, from your project's directory on the Mac:

```sh
rex do "$HOME/.config/dotfiles/config/rex/space.lua" \
  command=new name=my-project cwd="$PWD" \
  goal='Review the CLI and tests in parallel, then summarize the findings. Do not edit files.'
```

Select `my-project` in Rex's session picker, then chat in the `head` tab. Creation
does not switch the Mac app's selected session. Worker tabs preserve head focus.
The CLI prints the exact session, head block, and state directory as JSON.
Use the returned directory for subsequent commands:

```sh
rex do "$HOME/.config/dotfiles/config/rex/space.lua" \
  space="$HOME/.local/share/rex/spaces/my-project" command=status
rex do "$HOME/.config/dotfiles/config/rex/space.lua" \
  space="$HOME/.local/share/rex/spaces/my-project" command=open
```

`open` reuses a live head without duplicating it, or resumes its saved Pi
conversation in a new tab or session if it was closed. It does not replay the
initial goal. Defaults follow `XDG_DATA_HOME`; `space=/path` overrides them.
These manual commands run the checkout, which can lag behind the activated
configuration. Verify its revision before using it, and keep that checkout at
its current location while sessions use it. With `head.enable`, the picker
instead uses the immutable `space.lua` path recorded as `script` in the activated
`~/.config/rex/init.lua`. Use that exact script for installed-version checks;
rebuilding does not update the checkout or an existing head's saved commands.
It uses Rex's JSON, session/layout API, and subprocess streaming, plus macOS's
`lockf` for launch serialization. There is no Python runtime dependency or separate
Lua installation. Arguments use Rex's `key=value` syntax; pass `--args` with a JSON
object to preserve strings that look like numbers or booleans.

The head receives these commands in its persistent system prompt:

```sh
rex do /path/to/space.lua space=/path/to/space command=delegate task=api-check \
  prompt='Read the API module only. Report concrete bugs with file references. Do not edit.'
rex do /path/to/space.lua space=/path/to/space command=wait timeout=5
```

The actual head prompt pins the saved Rex endpoint and current session explicitly,
so worker launches cannot accidentally resolve against another local Rex server.
At most four workers can be active or unresolved. Task slugs cannot be reused.
`wait` exits 0 when all jobs exit successfully, 1 when a job fails or is
interrupted, and 2 with unfinished or unknown jobs. With Intercom enabled it yields
after at most five seconds, even if a longer timeout is requested. This lets the
head consume queued questions at its next model boundary instead of waiting for
a blocked worker to finish. The head handles pending asks and waits again.
`done` means Pi exited 0, not that the head independently verified its claims.
The head must read the reports and check the requested acceptance criteria.

### Worker questions

Each space has a random routing scope and stable head address in
`space.json` under `intercom`. The launcher explicitly loads the saved extension
path and sets `PI_INTERCOM_SCOPE_ID` and a distinct `PI_INTERCOM_STABLE_ID` for
the head and each worker. Other spaces and unrelated Pi sessions cannot discover
or address these peers through this broker scope. This is routing isolation,
not an operating-system security boundary against processes running as you.

The worker prompt provides the exact head address and tells workers to call
`intercom` with `action: "ask"` for a blocking clarification. The head replies
with `action: "reply"`, using the sender's full ID if several asks are pending.
The reply returns to the worker's original tool call, and the worker continues
the same task. Both transcripts retain the exchange. Progress updates use
`send`, not blocking asks. An unavailable head, delivery failure or ask timeout
is a blocker, never permission to guess. The upstream ask timeout defaults to
ten minutes. Idle heads wake on incoming questions; busy heads receive them at
a safe turn boundary. Intercom's existing inbound-trigger configuration applies.

To upgrade a space made before Intercom was added:

```sh
rex do "$HOME/.config/dotfiles/config/rex/space.lua" \
  space="$HOME/.local/share/rex/spaces/my-project" command=enable-intercom
```

Then quit the head in Pi when idle and run `open` to resume it. Do not interrupt
active work. Existing workers keep their original configuration; newly delegated
workers use Intercom. Enabling it again preserves the scope and head address.
`new` and `enable-intercom` accept `intercom=/path/to/pi-intercom/index.ts` for
another local installation. A missing extension fails with an install command
before creating the space. No extension is injected into unrelated Pi sessions.

Spaces created by the Python prototype keep the same state and Pi transcripts.
Quit an idle old head in Pi, then use the Lua `command=open` above. The resumed
head loads the current Lua commands instead of its old Python launcher instructions.
Do not restart a busy head or running workers just to switch launchers.

### State and boundaries

State is private to the current user under `~/.local/share/rex/spaces/<name>`:
`space.json` stores the goal, project directory, exact local Rex endpoint and IDs;
`head.jsonl` stores the head conversation; `tasks/<slug>/` stores the prompt,
worker transcript, streamed output and atomic exit result. Results survive closing
Rex. A lost launch response remains unresolved rather than silently launching
another worker. Inspect the saved IDs and Rex before repairing that state or
retrying. The helper never closes tabs or deletes state automatically.

This is a local, file-backed coordinator, not a sandbox. Workers share the same
checkout and user permissions. Assign disjoint edit ownership or serialize writes.
The approval boundaries in the prompts are instructions, not access controls;
Pi's existing permission setup still applies. Workers are one-shot processes.
Workers can initiate questions and receive their matching replies while running;
upstream print mode does not handle arbitrary new inbound requests while busy.
There is no automatic worktree isolation, scheduler, remote launching, or cloud
execution. Final reports and exit states remain file-backed, independent of the
broker's in-memory message delivery.

The design takes the single goal conversation and worker delegation from
[Amp Spaces](https://ampcode.com/news/spaces),
[Claude Projects](https://claude.com/resources/articles/projects-redesigned), and
[Cursor Projects](https://cursor.com/changelog/projects). Visible local jobs and
durable context follow [Pasky's Pi workflow](https://github.com/pasky/pi-agent-config#how-i-work-with-ai-agents).
[Pi Intercom](https://github.com/nicobailon/pi-intercom), recommended in the Alex JC
and Nicopreme references, supplies directed peer communication. Rex's installed agent guide
and [session export example](https://www.superlogical.com/rex/docs/automate/lua-scripts#example-export-the-session)
establish the session/block IDs used to track the work.

The coordinator is Lua and runs through `rex do space.lua`. For a model-backed smoke test,
give the head two facts that it must not include in its worker prompts. Have it
delegate two read-only jobs that ask for those facts through Intercom, then check
each worker received the correct reply and completed in the same task. Inspect
both saved conversations and the combined answer. These checks are distinct
from host activation.

## Orchestrated sessions

`orchestrate.lua` runs three layers of agents so that one conversation stays quiet
while long jobs run. You talk to the main agent. It hands each job to an
orchestrator, which runs the workers and reports back once.

| Layer        | Where it lives in Rex                                          | Hears from                      |
| ------------ | -------------------------------------------------------------- | ------------------------------- |
| Main agent   | One tab per piece of work in the session `main`                | You, and each orchestrator once |
| Orchestrator | Tab `Orchestrator` in a session named for the main agent's tab | Its workers                     |
| Workers      | Tabs beside the orchestrator in that same session              | Nobody                          |

A session is a space and a tab is a thread. `main` lists the agents you talk to,
and each one has a session of the same name for the work it hands off.

```text
session "main"                          session "calc"
  tab calc   main agent for calc  --->    tab Orchestrator
  tab docs   main agent for docs          tab engine   worker
                                          tab app      worker
                                        session "docs"
                                          ...
```

### How a job runs

The timeline is from the build that inspired this layout: 20 minutes, 8 workers
and one message to the main agent.

```text
              0          5 min        10 min        15 min        20 min
You           o asks for the build            o asks        o gets          o gets the
              |                               | something   ^ an answer     ^ result
              v                               v else        |               |
Main          ##.............................. ##############...............####
              | briefs      nothing arrives from the build                  ^
              v                                                             | final report,
Orchestrator  ##########--------------#########-----------------------#####  the only wake-up
              plans, writes  waits,     checks    waits, turn open     fix
              the briefs     turn open  results
                     |             ^        |                       ^
                     v 4 builders  |        v 4 reviewers           |
Workers              ============== results  =======================
                     one file each  stop here

## working   -- waiting with the turn still open   .. idle   == worker running
```

1. You ask the main agent for something large. It writes a brief and sends it to
   its orchestrator. That takes seconds, and the main agent is free again.
2. The orchestrator splits the job and starts workers in its own session.
3. Workers report to the orchestrator. Their results stop there. The main agent
   sees none of the builds, reviews or fixes.
4. The orchestrator waits in the foreground, so its turn never ends while workers
   run. It checks what comes back and starts more workers if the job needs them.
5. Meanwhile you can ask the main agent anything else and get an answer.
6. The orchestrator writes a final report and ends its turn. That is the one
   event the main agent is woken for.

The main agent is also woken when an orchestrator is stuck at a permission prompt
or question, because that needs an answer before the job can go on.

### Start it

Start a main agent. The first one creates the session `main`; later ones add a tab:

```sh
rex do "$HOME/.config/dotfiles/config/rex/orchestrate.lua" \
  command=main name=calc cwd="$PWD"
```

From the command palette (`Cmd+Shift+P`) the same step is **Orchestrate: New Main
Agent…**. It uses the focused pane's directory, asks for the name and shows the
session `main`. The action is defined in `init.lua`, and the Nix module points it
at the installed script.

That one command starts both agents: the main agent's tab in `main` and a session
`calc` with a tab `Orchestrator`. Each is told where the other is. Ask the main
agent for a job and it sends the brief to the orchestrator's tab with `rex send`,
then waits for it in the background. The orchestrator starts workers with
`command=worker`.

`main` refuses a name that a tab of `main` or a session already has, because Rex
allows duplicate labels and the tab would no longer match one session.

### How the wake-up works

Claude Code already reports its state to Rex through the hooks in
[Agent status](#agent-status): `working` on each prompt and tool call, `done` when
a turn ends, `blocked` on a permission prompt. `command=wait blocks=ID,ID` listens
for those reports from the named tabs and prints nothing while they all work.

| It prints, per tab             | Exit | Meaning                                                             |
| ------------------------------ | ---- | ------------------------------------------------------------------- |
| `done` on every line           | 0    | All finished. Read the reports.                                     |
| `blocked: ...` or `error: ...` | 2    | One needs an answer.                                                |
| `exited N`, `closed` or `gone` | 2    | The tab's agent is lost.                                            |
| `timeout`                      | 4    | Still working after `timeout=` seconds (default 540). Run it again. |

The main agent runs `wait` in the background, one per orchestrator. The
orchestrator runs it in the foreground for all its workers at once. If it ran in
the background the orchestrator's turn would end, Rex would see `done`, and the
main agent would be woken before the job finished.

Reports are files under `~/.local/state/rex/orchestrate/<job>/`: `report.md` from
the orchestrator and `<task>.md` from each worker.

### Limits

- Agents are interactive `claude` tabs with your normal permission settings.
  Every permission prompt in an orchestrator wakes the main agent.
- "One turn" is an instruction in the orchestrator's prompt, not a guarantee. An
  orchestrator that ends its turn early reports `done` early.
- Workers share one checkout. Give them separate files, as the build above did.
- Nothing closes tabs or sessions. Close a job's session when you have its report.
- The CLI example runs the script from this checkout. The palette action uses the
  copy the Nix module installs, so it changes only after a rebuild.

## Native head worker picker

`modules.shell.rex.head.enable` defaults to `false`. With Rex enabled, opting in
registers **Head: inspect worker** in the native command palette. Invoke it
directly in the head's session. The action requires a resolved app client, with
Remote Control enabled. For deterministic CLI targeting, use `rex -C CLIENT` to
name the app that should navigate. Rex can resolve an app for a registered CLI
action even without `-C`; the action checks the resolved context, not which flags
the caller supplied. A file-loaded action can lack that context and fail before
prompting. It finds that session's saved space under
`$XDG_DATA_HOME/rex/spaces`, or `~/.local/share/rex/spaces`. For a custom root,
pass the action's `space` argument as an absolute path. Ambiguous session mappings
fail instead of choosing a head. No agent or watcher starts when the config loads.

The picker shows one snapshot of worker names and process/report states, not
acceptance decisions or inferred pending questions. Selecting a row rechecks the
recorded session, block and attempt, resolves that block's live window, focuses
the exact worker and asks the invoking app to show that window. Server focus
alone does not switch the app's visible tab. Missing or detached blocks fail
visibly. It never falls back to the currently focused pane,
types into a terminal, sends a message, or starts a replacement. Cancellation
changes nothing. Busy, timeout, no-client and unsupported prompt errors also
leave state unchanged and report the reason.

This needs control API revision 17 and a capable connected Rex app. Call the
action directly, not through `rex.invoke`, an event callback or `pcall`.
Prompts can appear on every capable connected app, and the first answer wins.
They provide neither persistent panels nor rich cards. A prompt answer is not
secure authorization to publish, deploy or accept work.

Worker attempts are single-use. Before starting Pi or opening evidence for write,
the coordinator checks the saved session, block, attempt and running state,
refuses existing output/transcript/result files, then atomically creates a
permanent `started` directory. A competing launch or a crash cannot release that
claim. Existing task records without an attempt are inspect-only. Do not delete
the claim or evidence to retry. Inspect uncertain effects and delegate a new,
separately named task when a deliberate rerun is justified. This is replay
protection, not a sandbox against another process with the same user's access.

`python3 -m unittest tests.test_rex_head_contract -v` exercises the Lua actions
and worker entrypoint with a deterministic Rex contract fixture. It does not
certify the native palette. Native acceptance still needs a real API-17+ app,
competing workers and changed focus, a closed worker block, cancellation and
unavailable/busy clients. Do not infer Mac rendering from the Linux checks.

## Leaf document and diff reader

Leaf is disabled by default. To install the reader and its native Rex palette,
set both options in the host configuration:

```nix
modules.shell.rex = {
  enable = true;
  leaf.enable = true;
};
```

The package is `pkgs.my.leaf-reader`, pinned to upstream revision
`1fd9573697c2e2507cff5ef07a4b6f93a06e5729`, version 0.11.1. It installs the
`leaf` executable. `pkgs.my.leaf` is an unrelated Markdown previewer; do not
install both into the same profile. For the reader alone, add
`pkgs.my.leaf-reader` to `user.packages` without enabling the Rex integration.

After an authorized rebuild and `rex config reload`, open `Cmd+Shift+P` and
type `Leaf`. The native palette opens documents, working-tree/staged/branch
diffs and GitHub pull requests. It also offers agent selection, questions about
selected text and read-aloud controls. GitHub browsing needs authenticated `gh`;
inline video needs `ffmpeg`. Read aloud uses an online service.

Nix calls the packaged Lua `setup` directly with the absolute executable path.
Do not run `leaf rex install`, its alias `leaf plugin install`, or their
uninstall commands against the Nix-managed Rex config. A carried patch keeps
all palette actions registered, rather than rewriting `init.lua` as readers
open and close. Reader actions report an error when no reader is open. Config
loading does not start Leaf or an agent. Remote actions require `leaf` already
on that host's PATH; the patch removes upstream's automatic Cargo installation.
No remote host is enabled or changed by this option.

### Pin the receiving agent

Without a pin, Leaf sends selected context to the focused matching agent, then
a matching agent in the document's window, then another matching pane. A Rex
Spaces worker may receive it instead of the head. Choosing an agent CLI does
not distinguish a head from workers. With a selected CLI but no matching pane,
upstream can launch a new agent. This module sets no agent choice or routing
defaults and does not change an existing saved Leaf choice.

For deliberate head delivery, obtain the head's actual Rex block ID and launch
the reader with it, for example `LEAF_AGENT_PANE=block:actual-head-id leaf open README.md`.
The ID is runtime state, not a dotfiles constant. For palette-launched readers,
the Rex server process must inherit `LEAF_AGENT_PANE`; an export in an unrelated
shell does not configure the server. Verify the destination before sending
sensitive text. An invalid pin fails with clipboard fallback rather than
automatically choosing another pane. Delivery pastes text and presses Enter;
it is not a correlated Intercom request or an acceptance signal.

Disable `modules.shell.rex.leaf.enable` and rebuild/reload as part of a request to
remove the package and actions. No installer, host activation or config reload
runs during a package build. Leaf's reading state remains under
`${XDG_DATA_HOME:-~/.local/share}/leaf`, including `leaf.db`; disabling does not
delete it. The package build runs upstream Rust tests and the carried Lua
palette contract. `pkg-check leaf-reader` checks the Lua contract against a
fresh pinned checkout. These mocks do not prove routing or rendering in Rex;
native smoke checks still need an opened document/diff, palette controls and
delivery to a disposable pinned pane with a worker present.

## Recover conversations after a server restart

`packages/rex-durable` pins [fazxes/rex-durable at 0300f09](https://github.com/fazxes/rex-durable/tree/0300f09d455e1bc398419acfa9057af2464cbe24).
It saves layouts, directories and program identities every 30 seconds and after
terminal events. Rex restores the terminals; durable recovery starts the programs
in idle shells. It does not preserve processes, scrollback, in-flight replies or
background commands. Snapshots older than 30 days need explicit recovery.

Both new module options default to false. `modules.shell.rex.durable.enable`
installs the commands and six palette actions, including dry-run previews.
Each preview opens a retained terminal tab with its plan, errors and exit status.
It never runs recovery or types into an existing conversation.
`modules.shell.rex.durable.watch` additionally declares a macOS login service.
Neither is enabled on any host. Installing, starting the service and reloading
Rex each require authorization. Nix never runs upstream's installer.

Start a recoverable interactive conversation with `rex-durable-pi`, optionally
passing `--provider`, `--model`, `--thinking` or `--name`. It owns an exact JSONL
path and holds a kernel lock for the conversation's lifetime. Restore uses that
path and those options, with no initial prompt. A missing transcript or live lock
refuses launch. Print/RPC modes and positional prompts are rejected.

Bare Pi sessions are not opted in. The launcher's bundled Pi extension validates
the active transcript. Switching sessions, forking or navigating the conversation
tree disables automatic recovery, even if a snapshot predates the change or the
extension reloads. Resume the desired conversation manually in that case; this
version does not checkpoint Pi's selected branch. It requires Pi's 1.x extension
API, checked against the repo's pinned 1.1.0 and 1.3.0.

Amp already saves threads on its server. For an explicit `amp threads continue
T-…` invocation, recovery prepares that exact command without pressing Enter.
It never submits a prompt, uses `--last`, starts an executor or copies Amp's
transcript store. Bare Amp and execute-mode invocations are not restored.
Upstream fx, Claude and Codex recovery remains available; other programs are
typed but never run. `programs=false` suppresses those drafts, including Amp.

The Spaces coordinator owns recovery of its head and workers. Its transcripts
cannot enter the managed Pi directory through this launcher, regardless of a
space's custom root. Saved commands naming `space.lua` or `command=_worker`
are excluded too, including shell-wrapped commands in older checkpoints. These
guards apply to reopen, missing-tab repair and full rebuild. Recovery may recreate
their layout as empty shells, but never relaunches their commands. This does
not repair rex-undo's separate worker-replay risk; do not use undo to resume a
coordinator worker.

Commands use Rex's `key=value` syntax. `rex-durable` alone shows status:

```sh
rex-durable mode=save
rex-durable mode=reopen dry_run=true
rex-durable mode=checkpoint name=before-update
rex-durable mode=reopen from=before-update
rex-durable mode=repair from=before-update dry_run=true
rex-durable mode=repair from=before-update
```

`repair` deliberately recreates missing tabs and sessions and reopens eligible
conversations in surviving tabs. It records replacement IDs so repeating it does
not duplicate tabs. It does not run automatically when a tab closes. Use an
explicit checkpoint when choosing which layout to recover. Without `from`,
upstream selects the latest pre-drop checkpoint, or the latest snapshot.

Upstream keeps up to 144 history copies at ten-minute intervals and ten automatic
checkpoints from before large drops in tab or chat counts. These join the existing
ten per-server snapshots and manual checkpoints in the private state directory.
The port also retains upstream's fx parent-session selection, Claude PID/start-time
identity checks and Codex `--yolo` retention.

Run the watcher beside its Rex server. An explicit `server=unix:///path/to/socket`
also requires a separate `state_dir=/path/to/state`; remote URLs are refused.
Palette actions address the default local server. The wrapper serializes
operations and prevents duplicate watchers. Failed session, layout or process
reads abort rather than replacing the snapshot or treating an unknown pane as
idle. Writes check errors and rename private temporary files, but are not
fsync-backed power-loss recovery.

State and Pi transcripts live under `${XDG_STATE_HOME:-~/.local/state}/rex-durable`
with owner-only permissions. Snapshots can contain sensitive command arguments.
Disabling the module does not delete them. To roll back after an authorized
activation, disable both options and rebuild; stop the login service separately
if it is still running. Preserve transcripts and checkpoints unless deletion is
explicitly requested. An already running watcher keeps its old code until stopped.

`pkg-check rex-durable` runs the pinned-source Lua tests on an isolated Rex
server. The package build checks the launcher with fake CLIs, the Pi lifecycle
guard, Lua syntax and Linux process inspection. These are separate from real Pi
restart checks and native macOS activation tests.

## Reopen closed panes

On macOS, the Rex module loads [rex-undo](https://github.com/lakshaybhushan/rex-undo-extension)
from a revision-pinned Nix package. `Cmd+Shift+T` reopens the most recently closed
pane, tab, or session. The palette exposes **Reopen Closed Pane**,
**Show Closed Panes**, and **Clear Closed Panes**. The corresponding CLI actions
are `rex do undo_close`, `rex do undo_history`, and `rex do undo_clear`.

This starts programs again. It does not recover their processes or scrollback.
Commands with side effects run again. Agents resume when their conversation can
be identified, but may fall back to the latest conversation in the directory.
Agent startup flags, such as model and permission mode, are not preserved.
Inspect the history before reopening an agent worker or a destructive command.
Closing a worker is not a safe pause/resume operation for the Spaces coordinator.

The watcher retains the latest 50 closes under
`${XDG_STATE_HOME:-~/.local/state}/rex-undo`. History and logs contain command
lines, which can include credentials. A carried patch makes the state and Claude
record directories owner-only, including when Rex's config loader creates them.
`undo_clear` empties the history, ID map, and watcher log. It does not erase agent
transcripts or the separate Claude conversation records.

Nix calls the Lua `setup` entry point directly and merges the optional Claude
SessionStart hook into an existing, regular `~/.claude/settings.json`, preserving
other hooks. It leaves missing or symlinked settings alone, like the status-hook
activation below. The package supplies lsof and SQLite paths and selects Apple's
`/usr/bin/perl` for kernel argv inspection. Homebrew Perl lacks `syscall` support.
It does not run upstream's installer or uninstaller, reload Rex, or delete history.
Linux configuration does not load this macOS-only extension.

Apply requested changes through `hey re` and `rex config reload` without another approval. On an upgrade,
the old watcher keeps its loaded code. Before reloading, stop that supervisor and
its `rex do` child using upstream's `lib/watcher.sh` `watcher_stop` helper against
the state directory, or restart Rex at a time when ending terminals is acceptable.
Do not run upstream's installer against the Nix-managed config. To disable undo,
remove its module wiring, stop its watcher, and rebuild as part of the requested removal. Retain
or clear history separately according to whether it is still needed.

The package build runs the Lua regression tests. `pkg-check rex-undo` on macOS
also runs upstream's concurrent-supervisor and scratch-home installer tests.
Those use mocked Rex APIs and executables, not a real undo in the app. A native
smoke test still needs close/reopen checks for a pane, tab, session, and agent
conversation, plus repeated reloads without duplicate watchers.

## Recover agents after a restart

After Rex or the Mac restarts, agent panes come back as bare shells and Rex's
`program_resume_records` is empty. `rex-resume-agents` lists every terminal pane
with its session, block, cwd, the Pi or Claude session it last ran, the last
activity, the first user prompt, the final assistant message, and whether that
message shows unfinished work. It only reads; it sends nothing.

It finds the session two ways. Rex keeps numbered snapshot generations under
`<rex state>/servers/*/snapshot/blocks/<block>/<gen>/state.json`; generations
written after a restart drop the `resume.command`, so it reads the newest one
that still has it. When none does, it uses the block's UUIDv7 creation time and
picks a transcript in the same cwd that started within three minutes of it
(Pi: `~/.pi/agent/sessions/--<cwd>--/*_<id>.jsonl`; Claude:
`~/.claude/projects/<encoded cwd>/<id>.jsonl`). Two candidates make the pane
`ambiguous`; sessions already running in a live pane are never offered.

```sh
rex-resume-agents                 # table on a terminal, JSON when piped (--json/--table)
rex-resume-agents --resume c43179 01a27b03-b0bc-7ee1-a6f3-67cfb6286fa4
rex-resume-agents --resume c43179=SESSION_ID   # pick a candidate for an ambiguous pane
rex-resume-agents --resume c43179 --dry-run
```

`--resume` types `cd <cwd> && pi --session ID` (or `claude --resume ID`) into each
named pane, re-checking first that its foreground process is still a bare shell.
Nothing is resumed by default. Tests: `python3 -m unittest tests.test_rex_resume_agents`.

## Daily jj workflow

Rex owns task sessions; jj owns their checkouts. Set `AGENT` to one executable
name or path in your shell environment. Use an executable wrapper for flags;
`AGENT=1` is not an agent selection. Herdr remains available separately.

| Keys               | Action                                                 |
| ------------------ | ------------------------------------------------------ |
| Prefix + `a`       | Prompt for a task slug and base, then open its session |
| Prefix + `Shift+A` | Reopen the focused checkout's recorded session         |
| Prefix + `d`       | Open a fresh review tab for the focused checkout       |
| Prefix + `w`       | Switch between existing task sessions                  |

The command palette also exposes these as **New jj task workspace**,
**Open jj workspace session**, and **Review jj workspace**. The launcher opens
in a separate terminal, so it never sends shell commands into a running agent.
It keeps its result visible. Close that launcher tab when finished.

The same workflow is scriptable after activation:

```sh
rex-jj new issue-123-login --repo ~/src/project --base 'trunk()'
rex-jj open /path/to/existing/task
rex-jj review /path/to/existing/task
```

An agent isolating its own work adds `--no-session` to `new`. That creates only
the workspace, bookmark, and receipt, prints
`{"workspace", "bookmark", "receiptPath"}`, and opens no Rex session; `AGENT` is
optional and recorded as `unknown` when unset. `open` creates the session later
on demand.

`new` creates a named jj workspace and bookmark without fetching. Workspaces
live under `${XDG_DATA_HOME:-~/.local/share}/rex/workspaces/<repo-key>/<task>`;
creation from a child uses the same repository key. A stack uses its parent
bookmark as `--base`. Existing task names and destinations are rejected.
Git-only checkouts are rejected rather than initialized or converted.

Each session has `review` and `agent` tabs, with the agent active. `open` reuses
the recorded session even after a rename; after a session is closed, it creates
one for the existing checkout. Closing Rex tabs never deletes the workspace.
The helper stores session IDs and `receiptPath` in `.jj/rex-session.json`.
`agent-run` writes the durable receipt outside the checkout. If opening Rex
fails after creation, the helper keeps the workspace and prints its resume path.

The keybinding asks the invoking Mac client to select the new session. Remote
Control must be enabled in Rex. CLI calls print JSON without changing the app;
pass `--client CLIENT_ID` to select it, or use prefix + `w`.

Palette Review (prefix + `d`) runs `jj --no-pager diff --git` directly in a new
tab on the focused checkout's host. It needs only `jj`; press it again for a
fresh snapshot. The separate `rex-jj review` helper uses Hunk when Git and jj
both report the task checkout as their root and Hunk is installed. For an existing
non-colocated child on jj 0.46, verify `pwd` and `jj root`, run
`jj git colocation enable`, then reopen review. Never use `jj git init` to
convert an agent-created Git-only worktree.

Palette New and Open run the workspace helper on the focused checkout's host.
If the pinned executable is absent there, the launcher looks for `rex-jj` on
that host's PATH. The Mac module does not provision remote hosts. New and Open
need the helper, `jj`, `agent-run`, `AGENT`,
and a Rex CLI connected to the host's local socket.

Workspace creation does not prepare ignored dependencies or copy local secrets.
Use the target repository's environment setup in the new checkout. The
[environment benchmark and decision](../../docs/jj-workspace-environments.md)
documents why we retain normal Bun installs instead of a dependency-copy hook
or Clove, and how to repeat the comparison.

Review, publish, and cleanup follow the
[jj workspaces reference](../../skills/catalog/version-control/references/workspaces.md).
There is deliberately no delete-workspace key. Cleanup requires explicit
authority, preserved changes, and a closed or merged PR before forgetting a
workspace or removing its directory. Closing a session alone is not cleanup.

Run `hey check config/rex modules/shell/rex.nix` for source checks.
Apply the requested host change with `hey re` without another approval, followed by
`rex config reload`. The helper and these actions are not live before that.

## NUC connection

`init.lua` declares `nuc` at `https://nuc-rex.cinnamon-rooster.ts.net`, using
the host ID already registered in the Mac app. Keep that ID stable when renaming
the host. The shared Mac config makes this host available on both Macs.

`hosts/nuc/default.nix` enables Rex's separate `nuc-rex` Tailscale identity at
startup. It leaves the NUC's existing Tailscale Serve/Funnel configuration alone
and permits only the identity's owner. Enrollment is one-time runtime state;
the Nix configuration contains no auth key. The service runs as `emiller:users`
with an owner-only local socket, so new terminals use the NUC user's home,
shell, files, and permissions. Rex's state stays in `/var/lib/rex`; systemd's
`StateDirectory` ownership follows the service user, preserving the enrolled
Tailscale identity when switching from the default `rex` account.

Changing the service user restarts Rex and ends existing terminals. Check for
active work before deployment; existing terminals cannot change users in place.

Apply the server setting with an authorized `hey nuc` deployment. Apply the Mac
config with an authorized `hey re`, then `rex config reload`. Verify with
`rex hosts check nuc --json` and `rex -S nuc whoami --json`. A CLI connection
alone does not prove the app connected; `rex -S nuc client ls --json` must also
show the Mac app connected. Select a session listed by `rex -S nuc ls --json`
through that remote app client, then verify its session attachment. In a new
terminal, `whoami` and `pwd` should report `emiller` and `/home/emiller`.

## Verify a host

`rex hosts add` saves a host for the CLI only; the Mac app keeps its own list
(**Add Remote Host…** or `rex.host{}` in `init.lua`). A CLI connection alone
does not prove the app connected: `rex -S HOST client ls --json` must also show
the app, and the app must list the host, before telling anyone to pick it there.

## Writing `rex do` scripts

- The runtime is gopher-lua 5.1 without `io.popen`; run programs with
  `rex.exec(argv, {stdin=..., env=...})`, which returns `{code, ok, stdout, stderr}`.
- Arguments are `KEY=VALUE` and arrive in `rex.args`.
- A returned value prints JSON-encoded; use `print` for human output.
- Session labels are not unique: look one up with `rex ls --json` before
  `rex new`, and run the script twice to prove reruns don't duplicate.
- Use `rex send --submit -b "$block" "$text"` to paste text and press Enter
  atomically. Omit `--submit` to leave the text unsubmitted.

## Appearance

The Rex module pins vertical tabs on both Macs and selects themes using the
host's existing `modules.desktop.term.themeStack.variant`:

| Host           | Variant      | Light            | Dark             |
| -------------- | ------------ | ---------------- | ---------------- |
| MacTraitor Pro | `catppuccin` | Catppuccin Latte | Catppuccin Mocha |
| Seqeratop      | `seqera`     | SeqeraLight      | SeqeraDark       |

`themes-catppuccin.json` preserves the exact palettes imported from Ghostty on
MacTraitor Pro, including their custom IDs. `themes-seqera.json` maps the colors
from `config/ghostty/themes/SeqeraLight` and `SeqeraDark` into the same Rex JSON
format. These are palette snapshots, not live links to Ghostty's theme files.
The module derives the selected light/dark IDs from the chosen snapshot.

Rex stores these app preferences separately from `init.lua`. Nix sets the tab
style and selected theme IDs through macOS defaults. Home Manager writes the
theme JSON as NSData, the format Rex expects. It replaces the custom-theme list
on each activation; additional imports must be captured here to keep them.
Other Rex preferences and the appearance-mode selection are left alone.

Apply with an authorized `hey re`, with Rex quit, then reopen Rex. A Lua config
reload does not apply these preferences. To change the pinned themes, import
them in Rex, export only `Workspace.customThemes` from `com.superlogical.rex`
into the appropriate `themes-<variant>.json`, keeping one light and one dark
theme. Do not commit the whole preferences domain; it contains unrelated app
state.

## Agent status

Claude Code and Codex report state to Rex through the
[Program Status Protocol](https://www.superlogical.com/rex/docs/build/program-status)
(OSC 7501). `hooks/agent-status.sh` finds the pane's tty (hooks have no
controlling terminal) and emits `working`, `blocked`, `done`, or `clear`. It is
a no-op outside Rex. Activation (`rexAgentStatusHooks`) merges the hooks into
`~/.claude/settings.json` and `~/.codex/hooks.json`, keeping existing hooks.
Claude Code keeps its own terminal title, a short summary of its task, so each
Claude tab in a session gets a distinct name instead of "Claude Code ~/path".
Claude prefixes that title with a spinning `◐`/`◑` or `✳`, and Rex mobile lists
unlabelled tabs by their title. So on `Stop` the hook also renames a tab whose
label is still a default `Window …` (or a title it set before) to Claude's
`/rename` or AI title, read from the transcript. Labels you or an agent chose stay.
Setting `CLAUDE_CODE_DISABLE_TERMINAL_TITLE=1` is not an alternative: it also stops
Claude from writing the AI title.
Restart agent sessions after activation. Check with `rex api call --session "$REX_SESSION"
com.superlogical.terminal.program_status`.

## 1Password CLI

On macOS 27, `op` finds the desktop app by reading its settings from
`~/Library/Group Containers/2BUA8C4S2C.com.1password/`. macOS judges that read
by the terminal that launched `op`, not by `op`'s own signature. The kernel
denies it without a prompt, so `op account list` prints nothing and other
commands report `no account found for filter`. `op whoami --debug` shows the
cause: `settings.json: operation not permitted`. Upgrading `op` does not help.

Rex terminals run under Rex Server, not the Rex app. Grant Rex Server Full Disk
Access once per Mac. In System Settings → Privacy & Security → Full Disk Access,
click **+**, press `Cmd+Shift+G`, and add
`~/Library/Application Support/com.superlogical.rex/RexServer/Versions/Current/Rex Server.app`.
Then restart the server with `rex server stop` and `rex server start`. This ends
running sessions. The grant follows the bundle ID and team, so it also covers
the copy inside `Rex.app` and survives Rex updates. Verify with
`rex run --focus=false --wait -- op account list`, which should list your
accounts.

Herdr panes still fail. `herdr-core` is ad-hoc signed, so macOS ties any grant
to that exact build, and each rebuild drops it.

## Shortcuts

| Keys                                   | Action                              |
| -------------------------------------- | ----------------------------------- |
| `Ctrl+C`, then `Ctrl+C`                | Send an interrupt to the terminal   |
| Prefix + `c`, `n`, `p`                 | New, next, previous tab             |
| Prefix + `s`, `v`                      | Split below, right                  |
| Prefix + `f`, `Shift+F`                | Fork Pi into a right split, new tab |
| Prefix + `h/j/k/l`                     | Focus left/down/up/right            |
| Prefix + `x`, `z`                      | Close pane/tab/window, toggle zoom  |
| Prefix + `w`, `b`                      | Switch session, toggle sidebar      |
| `Ctrl+Shift+H/J/K/L`                   | Resize by 10                        |
| Prefix + `r`                           | Enter resize mode                   |
| Resize mode `h/j/k/l`, `Shift+H/J/K/L` | Resize, resize by 15                |
| Resize mode `=`, `Enter` or `Escape`   | Balance panes, leave mode           |

Bare `Ctrl+H/J/K/L` pass through to terminal applications. Other Rex shortcuts
keep their client defaults, including the `Cmd+Shift+P` command palette.

In a saved Pi conversation, wait for the current turn to finish. Press
`Cmd+Shift+P` and choose **Pi: Fork into Right Split** or **Pi: Fork into New Tab**,
or use the shortcuts above. Rex checks that the foreground process owns the Pi
status record before forwarding the shortcut. If Rex refuses a Pi pane, run
`/reload` in Pi to load `pi-rex`. The fork opens the selected branch in the same
working directory. Your unsent draft stays in the original pane.
See [pi-rex](../../packages/pi-packages/pi-rex/README.md#fork-into-a-split-or-tab).

Validate a draft on a Mac with Rex installed:

```sh
rex config check config/rex/init.lua
```

The macOS `rex-config` pre-commit hook runs this check whenever `init.lua`
changes. `hey check config/rex` runs it too. It finds the CLI on `PATH` or in
Rex's app bundle under `/Applications` or `~/Applications`. Missing Rex fails
with an installation hint. Linux omits this hook. Re-enter the dev shell to
refresh installed hooks after changing `flake.nix`.

This checks Lua loading against the installed CLI without contacting a server.
It does not check client actions, ineffective unbinds, or focus callbacks.

After an authorized `hey re`, run these on the machine running the Rex server:

```sh
rex config check
rex config reload
rex keymap
```

Rex does not watch the file. `rex keymap` reports server-side binding warnings,
including ineffective unbinds. To also validate client actions and merged
shortcuts, pass the client's keymap request with `rex keymap --request FILE`.
Without that request, it only checks the config's bindings. Shortcuts set in
the app override this file.

Neither command exercises the focus callbacks. Inspect the installed server's
arguments with `rex api describe session.focus_direction`, then test all four
prefix + `h/j/k/l` directions in a split layout. Check that double `Ctrl+C`
interrupts a foreground command and bare `Ctrl+H/J/K/L` reach the terminal.
In resize mode, check that unbound keys do not type into the terminal and that
both `Enter` and `Escape` exit the mode.

Reference: [Rex configuration](https://www.superlogical.com/rex/docs/customize/config).

## Visual explanations

`rex-image /path/to/example.svg` opens an image in a right split beside the
invoking pane, without moving focus. The default-false
`modules.shell.rex.image.enable` option installs this helper and Chafa.
Chafa sends the image through the Kitty graphics protocol; it does not
open a browser or send pixels into the agent's terminal output.

Ask Pi to "draw a concrete example beside you". The `pi-rex` extension teaches
it to create a labeled SVG or PNG and call `rex-image` through its existing
Bash tool. Other agents can use the same command. This implements the
[Rex visual-explanation example](https://x.com/amadeus/status/2120673662156354002)
without depending on the head-agent coordinator.

Run it inside Rex with both `REX_SESSION` and `REX_BLOCK` set. The file and
helper must exist on the server host; this command does not transfer files to
remote servers. Relative paths and paths containing spaces work. SVG, PNG,
and other Chafa-supported images are accepted; animations show one still frame.
The image fits the pane at launch. To change the drawing or its size, open it
again. Each call creates a new pane, retained after the renderer exits.

The command prints Rex's creation JSON with the new pane IDs. Save those IDs;
close only the panes you created, when asked. An uncertain launch must be
inspected before retrying. A successful launch is not proof that the renderer
succeeded or that the drawing is correct. Inspect the image before presenting
it, and keep runtime verification separate from the illustration.

Source checks: `python3 -m unittest tests.test_rex_image` and
`hey check config/rex modules/shell/rex.nix packages/pi-packages/pi-rex
tests/test_rex_image.py`. Native acceptance after an authorized activation:
open a labeled SVG and a PNG, confirm both remain visible after Chafa exits,
confirm the original pane keeps focus, and check that resizing/reopening still
leaves labels readable. No model configuration changes are required.

Known native limitation from the original helper inspection: the right edge of
the SVG's Head agent box was clipped. The cause is unresolved and this integration
does not change the renderer. PNG post-exit and narrow-pane acceptance remain
incomplete. Source tests and successful pane creation do not prove native Mac
rendering or remove those limitations.
