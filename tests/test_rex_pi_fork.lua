-- Run from the repository root with lua tests/test_rex_pi_fork.lua.
local actions, bindings, sent = {}, {}, {}
local foreground = { pid = 42, name = "node", argv0 = "pi" }
local records = {
  { app = "hey", owner = { pid = 42, name = "node" } },
  { app = "pi", owner = { pid = 41, name = "node" }, state = "done" },
}
local function noop() end
rex = {
  log = noop, host = noop, mode = noop,
  bind = function(keys, action) bindings[keys] = action end,
  action = function(action) actions[action.name] = action.run end,
  call = function(method, target)
    assert(target.session_id == "session" and target.block_id == "focused")
    if method == "com.superlogical.terminal.process" then return { foreground = foreground } end
    assert(method == "com.superlogical.terminal.program_status")
    return { records = records }
  end,
  client = { queue = function(action, args)
    assert(action == "pane.send_key")
    table.insert(sent, args.key)
  end },
}
dofile("config/rex/init.lua")
local ctx = { session_id = "session", block_id = "focused" }
local split, tab = actions[bindings["ctrl+c>f"]], actions[bindings["ctrl+c>shift+f"]]
for _, run in ipairs({ split, tab }) do
  local ok, err = pcall(run, ctx)
  assert(not ok and err:find("Focus a Pi terminal") and #sent == 0)
end
records[3] = { app = "pi", owner = { pid = 42, name = "node" }, state = "idle" }
foreground.argv0 = "-zsh"
assert(not pcall(split, ctx) and #sent == 0)
foreground.argv0 = "pi"
split(ctx)
tab(ctx)
assert(table.concat(sent, ",") == "ctrl+alt+f,ctrl+alt+t")
