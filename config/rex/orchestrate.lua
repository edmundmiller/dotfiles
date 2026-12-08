-- Three layers in Rex: a main agent you talk to, one orchestrator tab per job in
-- the main session, and a session named after that tab holding the job's workers.
--   rex do orchestrate.lua command=main name=main cwd=/project
--   rex do orchestrate.lua command=new name=job cwd=/project goal='...'   (in the main session)
-- init.lua actions load this file with their arguments in ORCHESTRATE_ARGS.
local args = ORCHESTRATE_ARGS or rex.args
local MAIN = args.session or rex.session_id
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

-- Session labels are not unique in Rex, so a second "job" would break the tab-to-session match.
local function unused(label)
  for _, session in ipairs(rpc("session.list", {}).sessions or {}) do
    if session.label == label then fail("a session named " .. label .. " already exists") end
  end
  return label
end

local function agent(label, cwd, role, prompt)
  local command = { args.agent or "claude", "--append-system-prompt", role }
  if prompt then table.insert(command, prompt) end
  return rex.layout.block({ flavor = SHELL, label = label,
    options = { command = command, cwd = cwd, exit = { on_completion = false } } })
end

local function wait_command(session_id, blocks)
  return "rex do -s " .. session_id .. " " .. quote(SCRIPT) .. " command=wait blocks=" .. blocks
end

local MAIN_ROLE = [[
You are the main session of a Rex orchestration. The person talks only to you, so stay
free to answer them. Hand every job larger than a quick answer to an orchestrator:

  ]] .. RUN .. [[ command=new name=<job-slug> cwd=<absolute project dir> goal='<complete brief>'

That opens an orchestrator tab named <job-slug> in this session and a session of the
same name for its workers. It prints JSON with "wait" and "report". Run the "wait"
command as a background command, then carry on; do not poll or read the tab meanwhile.
The wait command prints one line per tab when it ends:
- "done": read the "report" file and tell the person the result.
- "blocked", "error", "exited", "closed" or "gone": read the tab with
  rex capture -s "$REX_SESSION" -b <block> --trim | tail -n 60, then answer it with
  rex send and rex send-key enter, or ask the person. Then run the wait command again.
- "timeout": still working. Run the wait command again.
The brief is all the orchestrator knows: give the goal, scope, constraints and how to
verify the result.]]

local function main()
  local name, cwd = unused(slug(args.name)), directory()
  local created = rpc("session.create", { label = name,
    initial_windows = { { window_label = "main", layout = agent("main", cwd, MAIN_ROLE) } } })
  return { session_id = created.session_id, block_id = created.initial_windows[1].block_ids[1] }
end

local function new()
  local name, cwd, goal = unused(slug(args.name)), directory(), required("goal")
  local reports = STATE .. "/" .. name
  local made, err = rex.exec({ "mkdir", "-p", reports })
  if not made or not made.ok then fail(err or made.stderr) end
  os.remove(reports .. "/report.md")
  local workers = rpc("session.create", { label = name, initial_windows = { { window_label = "shell",
    layout = rex.layout.block({ flavor = SHELL, options = { cwd = cwd } }) } } })
  local role = [[
You are the orchestrator for the job "]] .. name .. [[". The main session started you
and hears nothing until you finish, so this whole job is ONE turn: ending your turn is
the signal that wakes it. Do not end your turn until the final report is written.

Split the job into at most four independent tasks and start one worker per task:

  ]] .. RUN .. " command=worker session=" .. workers.session_id .. " reports=" .. quote(reports) ..
    " cwd=" .. quote(cwd) .. [[ name=<task-slug> prompt='<complete brief>'

Each call opens a worker tab in your session "]] .. name .. [[" and prints its "block" and
"report". Then wait in the FOREGROUND, never in the background, for all of them at once:

  ]] .. wait_command(workers.session_id, "<block>,<block>") .. [[

It prints one line per worker when it ends:
- every line "done": read each worker's report file and check its claims yourself.
- "blocked" or "error": read that tab with rex capture -s ]] .. workers.session_id .. [[ -b <block> --trim | tail -n 60,
  answer it with rex send and rex send-key enter, then wait again.
- "exited", "closed" or "gone": that worker is lost. Leave it out of the next wait.
- "timeout": still working. Run the same wait again.
Start further workers for fixes or review as needed. When the job is verified, write
the final report to ]] .. reports .. [[/report.md, then end your turn with one line.
If you need a decision only the person can make, write the question to that file and
end your turn; the main session will come back to you.]]
  local tab = rpc("session.new_window", { session_id = MAIN, window_label = name, focus = false,
    layout = agent(name, cwd, role, goal) })
  return { session_id = workers.session_id, window_id = tab.window_id, block_id = tab.block_ids[1],
    report = reports .. "/report.md", wait = wait_command(MAIN, tab.block_ids[1]) }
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
-- shortcut: a status left over from an earlier turn is read as current, wait a moment after rex send.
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

local commands = { main = main, new = new, worker = worker, wait = wait }
return (commands[args.command] or function() fail("command must be main, new, worker or wait") end)()
