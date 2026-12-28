-- https://www.superlogical.com/rex/docs/customize/config
-- Use the shared Ctrl+C prefix without launching another terminal inside Rex.
-- Reload on the server host with: rex config reload

-- The Nix module loads the pinned macOS extension here. A source-only config
-- leaves this marker inert, so validation never starts an unmanaged watcher.
-- @rexUndo@
-- @rexDurable@
-- @rexHead@

-- Leaf is opt-in; Nix loads the pinned native palette without its installer.
-- @rexLeaf@

-- Local Mac review bridge. Older servers can still load the rest of the keymap.
if rex.plugin and os.getenv("HOME") == "/Users/emiller" then
  local previous = package.path
  package.path = os.getenv("HOME") .. "/.config/dotfiles/config/rex/?/init.lua;" .. previous
  rex.plugin({ name = "review-map", module = "review-map" })
  package.path = previous
end

-- Frontier dashboard palette (exploration branch feat/custom-rex-dashboard).
-- pcall: a removed worktree must not break the rest of this config.
package.path = "/Users/edmundmiller/.t3/worktrees/frontier/t3-21eef87f-e606e7340aec8a1d/dashboard/rex/?.lua;" .. package.path
local frontier_ok, frontier = pcall(require, "frontier")
if frontier_ok then
  frontier.setup({ url = "http://127.0.0.1:8103", key = "alt+cmd+f" })
else
  rex.log("warn", "frontier palette not loaded: " .. tostring(frontier))
end

-- Keep the NUC host's existing app identity across config reloads.
rex.host({
  id = "host:fa2e06a4-e832-41db-a474-a56f5f04ee0b",
  label = "nuc",
  endpoint = "https://nuc-rex.cinnamon-rooster.ts.net",
  icon = "globe",
})

-- Stable identity shared by the Mac configs for the NAS server.
rex.host({
  id = "host:ca157b92-36d0-42f3-8f95-e8801d106c7a",
  label = "unas",
  endpoint = "https://unas-rex.cinnamon-rooster.ts.net",
  icon = "globe",
})

-- Ctrl+C starts a sequence; press it twice to interrupt the foreground program.
rex.bind("ctrl+c>ctrl+c", "pane.send_key", { key = "ctrl+c" })

rex.bind("ctrl+c>c", "client.tab.new")
rex.bind("ctrl+c>n", "client.tab.next")
rex.bind("ctrl+c>p", "client.tab.previous")
rex.bind("ctrl+c>s", "pane.split", { direction = "down" })
rex.bind("ctrl+c>v", "pane.split", { direction = "right" })
rex.bind("ctrl+c>x", "client.close")
rex.bind("ctrl+c>z", "pane.zoom")
rex.bind("ctrl+c>w", "session.switch")
rex.bind("ctrl+c>b", "client.sidebar.toggle")

local function focused_cwd(ctx)
  local process, err = rex.call("com.superlogical.terminal.process", {
    session_id = ctx.session_id,
    block_id = ctx.block_id,
    args = {},
  })
  if err ~= nil then error(err, 0) end
  local cwd = process.foreground and process.foreground.cwd
  if cwd == nil then error("Cannot find the focused process directory; pass path explicitly", 0) end
  return cwd
end

if rex.plugin then
  rex.plugin({ name = "git-changes", module = "git-changes" })
  rex.action({
    name = "git_changes", title = "Git changes", args = { path = "string?" },
    run = function(ctx, args)
      local split, err = rex.session.new_split({
        anchor_id = ctx.block_id, direction = "horizontal", side = "after", focus = true,
        layout = rex.layout.block({
          flavor = "dev.dotfiles.git.changes", options = { path = args.path or focused_cwd(ctx) },
        }),
      })
      if err then error(err, 0) end
      return split
    end,
  })
  rex.bind("ctrl+c>g", "git_changes")
end

local function jj_workspace_command(command, cwd, args, client_id)
  if command == "review" then return { "jj", "--no-pager", "diff", "--git" } end
  -- Resolve the helper inside the launch tab, on the host that owns the checkout.
  local argv = { "/bin/sh", "-c", [[
    if [ -x "$0" ]; then exec "$0" "$@"; fi
    if command -v rex-jj >/dev/null; then exec rex-jj "$@"; fi
    echo 'Install rex-jj on this Rex session host and put it on PATH.' >&2
    exit 127
  ]], "@rexJj@", command }
  if command == "new" then
    table.insert(argv, "--repo")
    table.insert(argv, cwd)
    if args.task then table.insert(argv, args.task) end
    if args.base then
      table.insert(argv, "--base")
      table.insert(argv, args.base)
    end
  else
    table.insert(argv, cwd)
  end
  if client_id then
    table.insert(argv, "--client")
    table.insert(argv, client_id)
  end
  return argv
end

-- Open a separate terminal, never type into the agent.
local function jj_workspace_terminal(ctx, args, command)
  local cwd = args.path or focused_cwd(ctx)
  local argv = jj_workspace_command(command, cwd, args, ctx.client_id)
  local window, err = rex.session.new_window({
    window_label = command == "review" and "review" or "jj workspace",
    layout = rex.layout.block({
      flavor = "com.superlogical.terminal.shell",
      options = { cwd = cwd, command = argv, exit = { on_completion = false } },
    }),
  })
  if err ~= nil then error(err, 0) end
  return window
end

rex.action({
  name = "jj_workspace_new",
  title = "New jj task workspace",
  args = { path = "string?", task = "string?", base = "string?" },
  run = function(ctx, args) return jj_workspace_terminal(ctx, args, "new") end,
})
rex.action({
  name = "jj_workspace_open",
  title = "Open jj workspace session",
  args = { path = "string?" },
  run = function(ctx, args) return jj_workspace_terminal(ctx, args, "open") end,
})
rex.action({
  name = "jj_workspace_review",
  title = "Review jj workspace",
  args = { path = "string?" },
  run = function(ctx, args) return jj_workspace_terminal(ctx, args, "review") end,
})
rex.bind("ctrl+c>a", "jj_workspace_new")
rex.bind("ctrl+c>shift+a", "jj_workspace_open")
rex.bind("ctrl+c>d", "jj_workspace_review")

-- Orchestrated sessions (README): session "main" holds one main agent per tab; a session
-- named after the tab holds its orchestrators and workers. The module substitutes the script's path.
rex.action({
  name = "orchestrate_main",
  title = "Orchestrate: New Main Agent…",
  description = "Add a main agent tab to the main session, in the focused pane's directory",
  run = function(ctx, args)
    args.name = args.name or rex.ui.input({ title = "Main agent name", placeholder = "lowercase-with-hyphens", confirm = "Start main agent" })
    if args.name == nil then return end
    args.command, args.cwd = "main", args.cwd or focused_cwd(ctx)
    ORCHESTRATE_ARGS = args
    local ok, made = pcall(dofile, "@rexOrchestrate@")
    ORCHESTRATE_ARGS = nil
    if not ok then error(made, 0) end
    -- Show the main session in the app that asked. The CLI has no app to show it in.
    if ctx.origin ~= "api" then rex.client.queue("session.select", { session_id = made.session_id }) end
    return made
  end,
})

-- Only pi-rex knows the live branch after /tree. Its completion record can
-- outlive Pi, so check the foreground PID before forwarding a shortcut.
local function bind_pi_fork(binding, name, title, shortcut)
  local pending = {}
  local tab = name == "pi_fork_new_tab"
  rex.action({
    name = name,
    title = title,
    args = tab and { window_id = "string?" } or {},
    run = function(ctx, args)
      -- The Pi callback runs on a CLI connection, not the app that asked.
      -- Only consume a recent request from this exact source pane.
      local now = os.time()
      for block, request in pairs(pending) do
        if now > request.expires then pending[block] = nil end
      end
      if tab and args and args.window_id then
        local request = pending[ctx.block_id]
        if not request or request.session ~= ctx.session_id then return end
        pending[ctx.block_id] = nil
        local selected, err = rex.client.perform({
          client_id = request.client, action = "session.select",
          args = { session_id = request.session, window_id = args.window_id },
        })
        if err then error(tostring(err), 0) end
        return selected
      end
      local target = { session_id = ctx.session_id, block_id = ctx.block_id, args = {} }
      if ctx.session_id and ctx.block_id then
        local status = rex.call("com.superlogical.terminal.program_status", target)
        local process = rex.call("com.superlogical.terminal.process", target)
        local foreground = process and process.foreground
        for _, record in ipairs(status and status.records or {}) do
          if foreground and foreground.argv0 == "pi" and foreground.pid and foreground.name
            and record.app == "pi" and record.owner and record.owner.pid == foreground.pid
            and record.owner.name == foreground.name then
            if tab then
              if not ctx.client_id then error("Open the fork from the Rex app.", 0) end
              local previous = pending[ctx.block_id]
              if previous and previous.client ~= ctx.client_id then error("Another app is forking this pane.", 0) end
              pending[ctx.block_id] = { client = ctx.client_id, session = ctx.session_id, expires = now + 15 }
            end
            rex.client.queue("pane.send_key", { key = shortcut })
            return
          end
        end
      end
      error("Focus a Pi terminal with pi-rex loaded before forking.", 0)
    end,
  })
  rex.bind(binding, name)
end
bind_pi_fork("ctrl+c>f", "pi_fork_split", "Pi: Fork into Right Split", "ctrl+alt+f")
bind_pi_fork("ctrl+c>shift+f", "pi_fork_new_tab", "Pi: Fork into New Tab", "ctrl+alt+t")

-- Use the documented server API for directional focus. Client action names
-- vary by client; block_id must be explicit even though session_id is inferred.
local directions = { h = "left", j = "down", k = "up", l = "right" }
for key, direction in pairs(directions) do
  -- Bare Ctrl+H/J/K/L are unbound by default and pass through to applications.
  rex.bind("ctrl+c>" .. key, function(ctx)
    local _, err = rex.session.focus_direction({
      block_id = ctx.block_id,
      direction = direction,
    })
    if err ~= nil then
      error(err, 0)
    end
    return true
  end)

  -- Match Ghostty's direct resize shortcuts.
  rex.bind("ctrl+shift+" .. key, "pane.resize", { direction = direction, amount = 10 })
  rex.bind("resize/" .. key, "pane.resize", { direction = direction })
  rex.bind("resize/shift+" .. key, "pane.resize", { direction = direction, amount = 15 })
end

-- An exclusive mode prevents resize keystrokes from reaching the shell.
rex.mode("resize", { exclusive = true })
rex.bind("ctrl+c>r", "client.mode.enter", { name = "resize" })
rex.bind("resize/=", "pane.balance")
rex.bind("resize/enter", "client.mode.exit")
rex.bind("resize/escape", "client.mode.exit")
