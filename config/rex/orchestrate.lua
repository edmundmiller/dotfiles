-- Three layers in Rex: session "main" holds one main agent per tab, and a session
-- named after that tab holds its Orchestrator tabs and their workers.
--   rex do orchestrate.lua command=main name=job cwd=/project
-- That starts both the main agent and its orchestrator; jobs go to the orchestrator by rex send.
-- init.lua actions load this file with their arguments in ORCHESTRATE_ARGS.
local args = ORCHESTRATE_ARGS or rex.args
local SHELL = "com.superlogical.terminal.shell"

local function fail(message) error("rex-orchestrate: " .. message, 0) end

local function required(key)
  if type(args[key]) ~= "string" or args[key] == "" then fail(key .. " is required") end
  return args[key]
end

local function slug(value)
  if type(value) ~= "string" or #value > 64 or not value:match("^[a-z0-9][a-z0-9%-]*$") then
    fail("name: use 1-64 lowercase letters, digits or hyphens")
  end
  return value
end

local function directory()
  local cwd = required("cwd")
  if cwd:sub(1, 1) ~= "/" then fail("cwd must be an absolute path") end
  return cwd
end

local function quote(value) return "'" .. value:gsub("'", "'\"'\"'") .. "'" end

local SCRIPT = (debug.getinfo(1, "S").source:gsub("^@", ""))
if SCRIPT:sub(1, 1) ~= "/" then SCRIPT = os.getenv("PWD") .. "/" .. SCRIPT end
local RUN = "rex do " .. quote(SCRIPT)
local STATE = args.state or ((os.getenv("XDG_STATE_HOME") or (os.getenv("HOME") .. "/.local/state")) .. "/rex/orchestrate")

local attached
local function rpc(method, values)
  if values.session_id and values.session_id ~= attached then
    local _, attach_error = rex.call("session.attach", { session_id = values.session_id })
    if attach_error then fail(attach_error) end
    attached = values.session_id
  end
  local result, err = rex.call(method, values)
  if err then fail(err) end
  return result
end

-- Session labels are not unique in Rex: the first match is the session, so duplicates are refused.
local function find(label)
  for _, session in ipairs(rpc("session.list", {}).sessions or {}) do
    if session.label == label then return session.session_id end
  end
end

-- The Rex session hook tells every agent to rename its session; that would break the name match.
local KEEP = "\nNever rename a Rex session or tab, even if other instructions say to name the session: " ..
  "the names are how these agents and the person find each other."
local function agent(label, cwd, role, prompt)
  local command = { args.agent or "claude", "--append-system-prompt", role .. KEEP }
  if prompt then table.insert(command, prompt) end
  return rex.layout.block({ flavor = SHELL, label = label,
    options = { command = command, cwd = cwd, exit = { on_completion = false } } })
end

local function wait_command(session, blocks)
  return "rex do -s " .. session .. " " .. quote(SCRIPT) .. " command=wait blocks=" .. blocks
end

-- Starts both agents: the orchestrator first, so the main agent's prompt can name its tab.
local function main()
  local name, cwd = slug(args.name), directory()
  if name == "main" or find(name) then fail("a session named " .. name .. " already exists") end
  local home = find("main")
  for _, window in ipairs(home and rpc("session.view", { session_id = home }).windows or {}) do
    if window.label == name then fail("a tab named " .. name .. " already exists in main") end
  end
  local reports = STATE .. "/" .. name
  local made, err = rex.exec({ "mkdir", "-p", reports })
  if not made or not made.ok then fail(err or made.stderr) end

  -- The orchestrator's own pane is in the job session, so $REX_SESSION names it.
  local orchestrator = [[
You are the orchestrator for "]] .. name .. [[" in a Rex orchestration. The main agent, in
the tab "]] .. name .. [[" of the session "main", sends you jobs as messages and hears
nothing until you finish. Each job is ONE turn: ending your turn is the signal that wakes
it. Do not end your turn until the final report is written.

Split the job into at most four independent tasks and start one worker per task:

  ]] .. RUN .. ' command=worker session="$REX_SESSION" reports=' .. quote(reports) ..
    " cwd=" .. quote(cwd) .. [[ name=<task-slug> prompt='<complete brief>'

Each call opens a worker tab beside yours in the session "]] .. name .. [[" and prints its
"block" and "report". Then wait in the FOREGROUND, never in the background, for all of
them at once:

  ]] .. wait_command('"$REX_SESSION"', "<block>,<block>") .. [[

It prints one line per worker when it ends:
- every line "done": read each worker's report file and check its claims yourself.
- "blocked" or "error": read that tab with rex capture -s "$REX_SESSION" -b <block> --trim | tail -n 60,
  answer it with rex send and rex send-key enter, then wait again.
- "exited", "closed" or "gone": that worker is lost. Leave it out of the next wait.
- "timeout": still working. Run the same wait again.
Start further workers for fixes or review as needed. When the job is verified, write
the final report to ]] .. reports .. [[/report.md, then end your turn with one line.
If you need a decision only the person can make, write the question to that file and
end your turn; the main agent will come back to you.]]
  local job = rpc("session.create", { label = name, initial_windows = { { window_label = "Orchestrator",
    layout = agent("Orchestrator", cwd, orchestrator) } } })
  local block = job.initial_windows[1].block_ids[1]
  local target = "-s " .. job.session_id .. " -b " .. block

  local role = [[
You are the main agent for "]] .. name .. [[" in a Rex orchestration. The person talks
only to you, so stay free to answer them. Your orchestrator is already running in the tab
"Orchestrator" of the session "]] .. name .. [[". Hand it every job larger than a quick answer:

  rm -f ]] .. quote(reports .. "/report.md") .. " && rex send " .. target .. [[ '<complete brief>' \
    && rex send-key ]] .. target .. [[ enter

Then run this as a background command and carry on; do not poll or read the tab meanwhile:

  sleep 5 && ]] .. wait_command(job.session_id, block) .. [[


It prints one line when it ends:
- "done": read ]] .. reports .. [[/report.md and tell the person the result.
- "blocked", "error", "exited", "closed" or "gone": read the tab with
  rex capture ]] .. target .. [[ --trim | tail -n 60, then answer it with rex send and
  rex send-key enter, or ask the person. Then run the wait command again.
- "timeout": still working. Run the wait command again.
The brief is all the orchestrator knows: give the goal, scope, constraints and how to
verify the result. Give it one job at a time.]]
  local layout, result = agent(name, cwd, role), { job = { session_id = job.session_id, block_id = block },
    report = reports .. "/report.md" }
  if home then
    local tab = rpc("session.new_window", { session_id = home, window_label = name, layout = layout })
    result.session_id, result.window_id, result.block_id = home, tab.window_id, tab.block_ids[1]
  else
    local created = rpc("session.create", { label = "main",
      initial_windows = { { window_label = name, layout = layout } } })
    result.session_id, result.block_id = created.session_id, created.initial_windows[1].block_ids[1]
  end
  return result
end

local function worker()
  local name, report = slug(args.name), required("reports") .. "/" .. slug(args.name) .. ".md"
  local role = "You are a worker in a Rex orchestration. Do only the task you are given and do not " ..
    "start other agents. Write your report to " .. report .. " with what you did, what you verified " ..
    "and what you could not, then end your turn. If you are blocked, write the blocker there instead."
  local tab = rpc("session.new_window", { session_id = required("session"), window_label = name, focus = false,
    layout = agent(name, directory(), role, required("prompt")) })
  return { block = tab.block_ids[1], report = report }
end

-- Silent while every tab works. Ends when all are done (0), one needs attention (2), or on timeout (4).
-- shortcut: a status left over from an earlier turn is read as current, so the main agent sleeps before waiting.
local function wait()
  local state, order = {}, {}
  for id in required("blocks"):gmatch("[^,]+") do state[id] = "working"; table.insert(order, id) end
  local function report(extra, code)
    for _, id in ipairs(order) do print(id .. " " .. state[id]) end
    if extra then print(extra) end
    rex.stop(code)
  end
  local function settle()
    local working, attention = false, false
    for _, id in ipairs(order) do
      if state[id] == "working" then working = true elseif state[id] ~= "done" then attention = true end
    end
    if attention then report(nil, 2) elseif not working then report(nil, 0) end
  end
  local function record(id, r)
    if r.state == "blocked" or r.state == "error" then state[id] = r.state .. ": " .. (r.msg or r.kind or "")
    elseif r.state == "done" then state[id] = "done"
    else state[id] = "working" end
  end
  rex.on("terminal.program_status_changed", function(ctx, ev)
    if state[ctx.block_id] and (ev.id or "") == "" then record(ctx.block_id, ev.record or {}); settle() end
  end)
  rex.on("terminal.child_exited", function(ctx, ev)
    if state[ctx.block_id] then state[ctx.block_id] = "exited " .. tostring(ev.exit_code); settle() end
  end)
  rex.on("block_closed", function(_, ev)
    if state[ev.block_id] then state[ev.block_id] = "closed"; settle() end
  end)
  -- rex do --for ends silently with status 0, which reads as success, so time out here.
  rex.after(tonumber(args.timeout) or 540, function() report("timeout", 4) end)
  -- A report sent before the handlers were listening would otherwise be missed.
  for _, id in ipairs(order) do
    local now, err = rex.call("com.superlogical.terminal.program_status",
      { session_id = rex.session_id, block_id = id, args = {} })
    if err then state[id] = "gone"
    else for _, r in ipairs(now.records or {}) do if (r.id or "") == "" then record(id, r) end end end
  end
  settle()
end

local commands = { main = main, worker = worker, wait = wait }
return (commands[args.command] or function() fail("command must be main, worker or wait") end)()
