# Project scaffold example

This example assumes an existing pnpm project with `lint` and `test` scripts and a committed `pnpm-lock.yaml`. Adapt the tools and commands to the project. Keep existing package scripts as their implementation; mise adds setup, dependency ordering, and lifecycle wiring.

## Project configuration

Create `mise.toml`:

```toml
[tools]
node = "24"
pnpm = "10"

[task_config]
includes = ["mise-tasks"]

[tasks.setup]
description = "Prepare project dependencies"
depends = ["deps:install"]

[tasks.check]
description = "Run all project checks"
depends = ["lint", "test"]

[hooks]
postinstall = { task = "setup" }
```

`mise install` prepares tools and invokes setup through `postinstall`. Setup remains callable explicitly in noninteractive environments and is safe to repeat. Do not put `mise install` inside this setup graph. Where the installed mise version lacks task-reference hooks, use `postinstall = "mise run setup"` and verify that form instead.

## File tasks

Create `mise-tasks/deps/install`:

```bash
#!/usr/bin/env bash
#MISE description="Install locked project dependencies"
set -euo pipefail
exec pnpm install --frozen-lockfile
```

Create `mise-tasks/lint`:

```bash
#!/usr/bin/env bash
#MISE description="Check source lint rules"
#MISE depends=["deps:install"]
set -euo pipefail
exec pnpm run lint
```

Create `mise-tasks/test`:

```bash
#!/usr/bin/env bash
#MISE description="Run the test suite"
#MISE depends=["deps:install"]
set -euo pipefail
exec pnpm run test
```

Make these files executable. Both leaf tasks work independently. In one `check` invocation, their shared dependency runs once, then lint and tests can run in parallel. If these commands write the same generated files, separate generation into its own prerequisite rather than letting them race.

Do not add freshness caching until dependency installation is correct. If adding it later, account for deleted or incompatible installed dependencies, not just a lockfile timestamp.

## Extend the scaffold only where needed

- For code generation, create `generate` with `depends = ["deps:install"]`, then put `depends = ["generate"]` on consumers that need its outputs. An unordered `depends = ["deps:install", "generate"]` alone does not make generation wait for installation.
- For local Git hooks, add a `hooks:install` task using the project's existing manager, then include it in local `setup`. If that manager comes from project dependencies, declare `depends = ["deps:install"]` on `hooks:install`. Do not require Git-hook installation in CI unless its manager explicitly supports that use.
- For new file-task arguments, add `#USAGE` metadata. For example, `#USAGE flag "--fix" help="Apply fixes"` provides `usage_fix` as a string boolean. Branch on `"${usage_fix:-false}" = true`, and keep the aggregate `check` on the read-only path.
- For automatic lockfile synchronization, a `[[watch_files]]` entry can set `patterns = ["pnpm-lock.yaml"]` and `task = "deps:install"`. It requires an activated shell and runs on a later prompt, so it supplements explicit setup rather than replacing it. Add it only if the project's workflow needs automatic installs.
- For a monorepo, keep workspace-wide installation at the owning root and use qualified task names for cross-project dependencies. Avoid creating a separate install workflow in each package.

## Bootstrap and checks

Have existing CI or agent bootstrap entrypoints install the declared tools and run `mise run setup`. The postinstall hook may already have run setup, which is why repeating it must be safe. Then use `mise run check` for validation. Respect repositories where Nix or another bootstrap owner installs the tools instead.

Verify with the real project, not only with task listings:

```sh
mise tasks validate
mise tasks deps check
mise run setup
mise run setup
mise run lint
mise run check
```

Run the install hook through `mise install` in an isolated project when verifying its behavior. Test actual package installation with the project's real manifest and lockfile; replacing pnpm with a fixture can validate task scheduling, but cannot prove dependencies install correctly.
