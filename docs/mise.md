---
purpose: Explain project-local tasks, environment setup, and the hey migration.
applies_to: Dotfiles development and other projects adopting the same pattern.
entrypoint: mise trust, then mise tasks.
verification: mise tasks validate and python3 -m unittest tests/test_mise_tasks.py.
update_when: Task discovery, shell integration, or migration behavior changes.
---

# Project-local commands with mise

Mise owns project environment variables and discovers executable file tasks in
`bin/hey.d/`. Thin Bash entrypoints carry `#MISE` metadata and call native Bend
controllers in `packages/hey/`; task execution does not require Nushell.
`mise.toml` sets `[task_config].includes = ["bin/hey.d"]`.
Mise skips dot-prefixed subdirectories. Mechanical helpers such as the Homebrew
process wait remain hidden in `.lib/`; typed task policy stays in Bend.
There is no global task catalog or second dispatcher.

Related tasks live in subdirectories. Mise turns the path into a colon-separated
name: `nuc/status` is `nuc:status`. A directory's `_default` keeps its short
entrypoint: `nuc/_default` is `nuc`. Common commands such as `check`, `dev`,
and `rebuild` stay at the root. For example:

```text
bin/hey.d/
  check
  dev
  rebuild
  ergodox/
    build
    flash
  nuc/
    _default
    status
    worktree
  skills/
    sync
    update
```

```sh
mise trust                    # after reviewing this checkout's config and tasks
mise tasks --extended         # names, aliases, and source paths
mise run check --plan
mise run re --help
mise run nuc:worktree --help
hey check --plan              # same task, compatibility spelling
mise run dev                  # enter the default Nix shell explicitly
mise run dev full             # include deployment tools
mise run dev default nu --version
```

The `hey` executable only forwards to mise. It works with any project's tasks,
not only dotfiles. With no arguments it lists tasks. Existing hyphenated names
remain aliases, so `hey nuc-status` and `mise run nuc:status` run the same file.
`re`, `u`, and `nuc-wt` also remain aliases. From outside dotfiles use
`mise --cd "$DOTFILES" run <task>`.
An inherited `FLAKE_DIR` no longer redirects a task into another checkout.
The dispatcher only forwards arguments. Native controllers are packaged
separately; checkout launchers build the current `#hey` package before executing
them. Source edits need no host activation, though compilation may run on first
use. Tasks preserve the caller's tool order on PATH after mise applies the
project environment. Privileged operations add their required paths only in the
selected child environment.

Tasks keep the existing guards, argument parsing, and terminal access for sudo,
SSH and interactive commands. A requested host change includes its rebuild,
deployment, and necessary service restarts without another approval. Leave
unrelated pending drift alone. Cleanup and publication retain their boundaries under
[the command policy](adr/0001-agent-command-policy.md).

# Project environments

This repo's `mise.toml` owns its project environment. Entering the directory sets the
Beads variable and adds `bin` to PATH. It does not evaluate the flake or install
Git hooks. Enter `mise run dev` when you need the Nix shell and
its hook setup. `dev` resolves GitHub credentials for the Nix child without
changing the caller's `NIX_CONFIG`.

Move `.envrc.local` values into an ignored `mise.local.toml` `[env]` table.
No private local files are migrated automatically.

Direnv and nix-direnv are no longer installed or configured by this repository.
After an authorized host rebuild, open a new terminal to discard any environment
from the old shell hook. Migrate other projects' `.envrc` files to mise before
relying on their automatic environments.

For another project, put its environment in its own `mise.toml` and its commands
in its own `bin/hey.d/`, with `[task_config].includes = ["bin/hey.d"]`.
Use `[env]` values for exports, `_.file` for dotenv,
and `_.path` for PATH additions. Review shell code rather than blindly importing
`.envrc`; `use flake` is not a mise directive. Keep Nix development shells
explicit when their setup has side effects. See the
[upstream migration guide](https://mise.jdx.dev/direnv.html).

# Coding agents get the directory's tools

An agent's command shell is not interactive, so `mise activate` never runs in
it. Following [mise's agent guide](https://mise.jdx.dev/agents.html), the agent
modules run `mise hook-env` before each command instead, so a command sees the
tools and `[env]` of the directory it starts in:

| Agent       | Mechanism                                                        | Owner                   |
| ----------- | ---------------------------------------------------------------- | ----------------------- |
| Claude Code | `SessionStart` hook appends the line to `$CLAUDE_ENV_FILE`       | `modules/agents/claude` |
| Pi          | `shellCommandPrefix` in the managed settings                     | `modules/agents/pi`     |
| Codex       | `post.zshenv`, for `zsh -lc` shells that carry `CODEX_THREAD_ID` | `modules/agents/codex`  |

Pi's prefix covers its built-in Bash tool only; an extension that replaces the
tool sets up its own shell. OpenCode and Amp have no equivalent wired here: use
`mise x -- <command>` there. A config mise does not trust is not loaded, and
missing tools are not installed for you.

Activation also runs `mise skills sync --global`, which links mise's built-in
`mise` skill into `~/.agents/skills` (and from there into `~/.claude/skills`).
The skill ships with mise 2026.12.9 and later; older releases link nothing.

Host-wide tools belong in Nix or Homebrew, not `mise use -g`. A global tool
applies in every directory, and a project with `locked = true` then warns on
each command that its lockfile lacks it. `modules.shell.mise.ownGlobalConfig`
keeps `~/.config/mise/config.toml` empty and read-only for that reason.

# Optional MCP access stays scoped to a checkout

No global mise MCP server is installed. In a client that supports local stdio
servers, configure the absolute result of `command -v mise` with arguments
`["--cd", "/absolute/path/to/checkout", "mcp"]`. For Claude Code, run this from
the intended checkout after reviewing and trusting it:

```sh
claude mcp add --scope local mise -- "$(command -v mise)" --cd "$PWD" mcp
```

Restart the server after editing tasks or configuration. Prefer `mise://tasks`
for discovery. `mise://env` may expose secrets from local overrides, and
`run_task` can activate hosts or publish changes. Run host-mutating tasks needed
for the requested change without a second approval. Do not blanket-approve
unrelated tasks or publication. An MCP connection alone grants no authority.
See [mise MCP documentation](https://mise.jdx.dev/mcp.html).
