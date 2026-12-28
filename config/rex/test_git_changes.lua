-- Run from the repo root with lua config/rex/test_git_changes.lua.
-- Replay the Git and terminal inputs from packages/file-viewer/compare-terminal.py.
local block, root = { methods = {}, keys = {} }, "/tmp/work tree"
local instance = { id = "block:self", options = { path = root }, state = {}, cache = {} }
local shell = "com.superlogical.terminal.shell"
local blocks = { { block_id = instance.id, flavor = shell }, { block_id = "block:other", flavor = shell } }
local status = " M example.txt\0"
local delta = "M\0example.txt\0"
local patch = "-before_marker\n+after_marker\n"
local trees = "worktree /tmp/work tree\0branch refs/heads/main\0\0worktree /tmp/work tree/sub\0branch refs/heads/topic\0\0"
local agents = {
  ["block:other"] = {
    program_status = { records = { { state = "idle" }, { state = "working" } } },
    process = {}, pwd = { pwd = "file://host/tmp/work%20tree" },
  },
}
local function identity(x) return x end
local attached = false
rex = {
  block_type = function() return block end,
  tui = { style = function() return identity end },
  text = { width = string.len, truncate = identity, truncate_left = identity },
  session = {
    view = function() return { session_id = "session:test" } end,
    list_blocks = function() return { blocks = blocks } end,
    open_items = function(args) return args.items[1] end,
  },
  call = function(method, target)
    assert(target.session_id == "session:test" and target.block_id ~= instance.id)
    if method == "session.attach" then attached = true; return {} end
    if not attached then return nil, "stream not attached" end
    return assert(agents[target.block_id][method:match("[^.]+$")])
  end,
  exec = function(argv)
    local cmds = { config = "", ["rev-parse"] = root, ["merge-base"] = "abc", status = status, worktree = trees,
      diff = table.concat(argv, " "):find("--name-status", 1, true) and delta or patch }
    for _, arg in ipairs(argv) do if cmds[arg] then return { ok = true, stdout = cmds[arg] } end end
    error(table.concat(argv, " "))
  end,
}
dofile("config/rex/git-changes.lua")
local function run(name) return block.methods[name].run(instance) end
local function screen()
  local lines = {}
  block.draw(instance, { width = 140, height = 40, print = function(_, _, _, text) table.insert(lines, text) end })
  return table.concat(lines, "\n")
end
block.create(instance)
assert(screen():find("› M  example.txt", 1, true) and screen():find(patch, 1, true))
assert(block.keys.enter(instance).path == root .. "/example.txt")
block.keys.W(instance)
assert(screen():find("› working  main", 1, true))
run("worktrees")
table.insert(blocks, { block_id = "nested", flavor = shell, placement = "placed" })
agents.nested = { program_status = { records = { { state = "working" } } },
  process = { foreground = { cwd = root .. "/sub/lib" } } }
run("worktrees")
assert(screen():find("› working  main", 1, true) and screen():find("working  topic", 1, true))
run("worktrees")
agents["block:other"].program_status.records[2].state = "blocked"
run("worktrees")
assert(screen():find("› working  topic", 1, true))
run("worktrees")
status = "R  new name\0old\0D  gone\0?? :*.txt\0"
delta = "R100\0old\0new name\0D\0gone\0A\0committed\0"
run("refresh")
assert(screen():find("M  new name\n  D  gone\n  A  committed\n  ?  :*.txt", 1, true))
block.keys.b(instance)
assert(not screen():find("committed") and run("select").path == root .. "/new name")
block.keys.j(instance)
assert(run("select") == nil and screen():find("› D  gone", 1, true))
run("next_file")
assert(run("select").path == root .. "/:*.txt" and not screen():find("before_marker"))
