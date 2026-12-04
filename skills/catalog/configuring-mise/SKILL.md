---
name: configuring-mise
description: Scaffolds mise project configuration with executable file tasks, task dependencies, tool declarations, setup workflows, and lifecycle hooks. Use when starting a project, adding mise, or improving its task and bootstrap configuration. Not for discovering or running an already-configured workflow through mise MCP.
---

# Configuring mise

Set up the project's repeatable workflow in mise, including the file tasks, dependency edges, and hooks the user would otherwise have to request afterward. Existing mise MCP discovery can show agents what is available; this skill teaches agents to configure what should be available.

## Start with the project

Read its guidance, manifests, lockfiles, scripts, CI, and existing mise configuration. Identify the runtime, package manager, install command, checks, generated prerequisites, and local hook manager. Reuse their implementations rather than introducing a competing package manager or check script.

For a new project, establish only the workflows it needs now:

- Tool and environment declarations in `mise.toml`.
- A rerunnable `setup` workflow that installs project dependencies and prepares required generated files or local hooks.
- Described tasks for the implemented development, build, and check commands. Make `check` aggregate the checks that actually exist, not placeholder tasks.
- File tasks for scripted steps and command families, with explicit dependency edges.
- Lifecycle hooks where automatic execution saves a repeated manual step. Keep an explicit task for the same operation.

Read [the scaffold example](references/project-scaffold.md) when creating configuration. Adapt it to the project's language and task directory; it is not a requirement to adopt Node or pnpm.

## Declare tools and project dependencies separately

Use `[tools]` for runtime and CLI versions shared by the project, rather than undocumented global installs. `mise use <tool>@<version>` writes a project declaration and installs the tool; review the target file and resulting changes. Use explicit versions consistent with existing pins and lockfile policy. If Nix or another declared toolchain owns a tool, retain that ownership instead of declaring a second installer.

Application libraries belong in the language's dependency manifest and lockfile, not `[tools]`. Install them through a task such as `deps:install` using the package manager's reproducible install command. A task's `tools` table is appropriate for a CLI needed only there; those tools do not propagate to its dependencies.

Use `[env]`, `_.path`, and `_.file` for shared variables, PATH additions, and dotenv loading. Keep private values in ignored local configuration or the project's secret mechanism. Task-local `env` does not configure dependency tasks; put shared values at the project level or declare them on the tasks that consume them.

## Write native file tasks

- Default to `mise-tasks/` in a new repo; retain an existing configured task directory. Setting `[task_config].includes` replaces the defaults, so retain every directory the project still uses.
- Write executable scripts with a shebang in the project's scripting language and a `#MISE description="..."` header. Set their executable bits. Keep short commands in TOML when a file would add no scripting value.
- Group related scripts into directories. `mise-tasks/deps/install` becomes `deps:install`; `mise-tasks/test/_default` becomes `test`. Use aliases for old names rather than duplicate scripts.
- Put metadata beside the script with `#MISE` headers, including `depends`, `tools`, `env`, `sources`, and `outputs` when needed. Keep reusable logic in its owning modules, not a central dispatcher keyed on task names.
- For new parameterized scripts, use `#USAGE` declarations and read the parsed `usage_*` variables. This gives task help and completions without a second parser. Retain a working existing parser with `raw_args=true` and forward `"$@"` literally. `raw=true` is separate and gives direct terminal access.
- File tasks run from the project config root unless `dir` overrides it. Use `MISE_PROJECT_ROOT` for project paths rather than assuming the caller's current directory.

## Encode the dependency graph

- Use `depends` to schedule prerequisites. Independent dependencies run in parallel; listing `install` before `generate` does not sequence them. Make `generate` depend on `install`, then its consumers depend on `generate`.
- Make each leaf task declare its own prerequisites so running `test` directly works as well as running `check`. Mise runs an identical shared dependency once within a task invocation.
- Use `wait_for` only to wait for a task that is already scheduled; it does not schedule the prerequisite. Use `depends_post` for follow-up work and confirm its failure semantics on the supported mise version before relying on it for cleanup.
- Keep orchestration in mise's graph instead of chains of nested `mise run` calls. A short aggregate task can have only a description and `depends`.
- Add `sources` and `outputs` for repeatable expensive steps once their inputs and outputs are known. Include relevant manifests, lockfiles, and configuration. Do not use a made-up success marker that stays valid after dependencies or generated files disappear. Keep live readiness and deployment checks uncached.

## Wire hooks and bootstrap callers

- Choose the event deliberately. `[hooks].postinstall` runs after mise tool installation; `enter`, `leave`, and `cd` require shell activation. `[[watch_files]]` reacts at activated shell prompts, not in a background watcher.
- Have hooks reference tasks, for example `postinstall = { task = "setup" }`, rather than copy their commands. Keep hook work rerunnable. Avoid installs or expensive checks on every `cd`; use explicit setup or a narrow lockfile watch when appropriate.
- A setup task invoked by `postinstall` must not invoke `mise install` again. Bootstrap callers install tools first, then run setup explicitly. A directory hook alone cannot prepare a fresh CI or noninteractive agent session.
- If the repo uses Git hooks, include installation through its existing hook manager in local setup. Keep read-only checks in `check`; keep auto-fixes separate. Do not replace an established hook manager just to add mise.
- Update existing CI, agent setup/resume scripts, and onboarding commands to call the same tasks rather than duplicating install and check logic. Do not create agent-specific configuration or set up another MCP server unless that integration is requested.

## Verify the scaffold

Run `mise tasks validate` and inspect `mise tasks deps check`. In a disposable checkout or fixture, run setup twice, then run a leaf check directly and the aggregate check. Confirm prerequisites execute before consumers, a failing prerequisite prevents its consumer, and setup works without interactive shell activation. Check executable task discovery and task help where arguments were added.

Exercise any added hook through its actual event, not just by calling its task. Test invalidation if `sources` and `outputs` were added. Keep deployment, credential fetching, and other external effects out of scaffold validation unless independently authorized.

## Look up configuration details

Use these upstream references for the configuration you are writing. Check compatibility with the project's supported mise version; current docs can describe newer or experimental features.

- [File tasks](https://mise.jdx.dev/tasks/file-tasks.html) for executable scripts, namespaces, and metadata; [task arguments](https://mise.jdx.dev/tasks/task-arguments.html) for `#USAGE` syntax.
- [Task configuration](https://mise.jdx.dev/tasks/task-configuration.html) for accepted fields; [dependency scheduling](https://mise.jdx.dev/tasks/architecture.html) for execution order.
- [Hooks](https://mise.jdx.dev/hooks.html) for lifecycle events, task references, and file watches.
- [Tool declarations](https://mise.jdx.dev/dev-tools/) for runtimes and CLI dependencies; [CI integration](https://mise.jdx.dev/continuous-integration.html) for bootstrap callers.
- [LLM documentation index](https://mise.jdx.dev/llms.txt) when the topic is not covered above. Find the relevant page there and read that page, rather than loading the entire documentation set into context.
