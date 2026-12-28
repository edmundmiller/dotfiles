local Changes = rex.block_type({ name = "dev.dotfiles.git.changes", title = "Git changes" })
local rank = { idle = 1, done = 2, error = 3, blocked = 4, working = 5 }

local function git(s, ...)
  local argv = { "git", "--no-optional-locks", "--literal-pathspecs", "-C", s.root,
    "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null" }
  for _, word in ipairs(s.filters) do table.insert(argv, word) end
  for _, word in ipairs({ ... }) do table.insert(argv, word) end
  local result, err = rex.exec(argv, { timeout = 5, env = {
    GIT_NO_LAZY_FETCH = "1", GIT_ALLOW_PROTOCOL = "", GIT_TERMINAL_PROMPT = "0",
  } })
  if not result then return nil, tostring(err) end
  if not result.ok then return nil, result.stderr ~= "" and result.stderr or "Git failed" end
  return (result.stdout:gsub("\n$", ""))
end

-- Both formats have NUL-delimited paths. Status puts a rename's destination
-- first; diff --name-status puts it last. Keep both for the patch pathspec.
local function records(data, status)
  local files, field = {}, data:gmatch("[^%z]+")
  for token in field do
    local code = status and token:sub(1, 2) or token:sub(1, 1)
    local path, old = status and token:sub(4) or field(), nil
    if code:find("[RC]") then
      old = field()
      if not status then path, old = old, path end
    end
    local mark = code == "??" and "?" or code:find("D") and "D" or code:find("A") and "A" or "M"
    table.insert(files, { path = path, old = old, mark = mark })
  end
  return files
end

local function diff(s, ...)
  return git(s, "diff", "--no-color", "--no-ext-diff", "--no-textconv", "--ignore-submodules=all", ...)
end

local function preview(self)
  local s = self.state
  -- Rex snapshots state to disk. Keep file contents in the transient cache.
  local lines = {}
  self.cache.lines, s.offset, s.message = lines, 0, nil
  local file = s.files[s.row]
  if not file then s.message = "No changes"; return end
  if file.mark == "?" then s.message = "Untracked · Enter to view"; return end
  local patch, err = diff(s, s.base, "--", file.path, file.old)
  if not patch then s.message = err; return end
  if patch == "" then s.message = "No net change · Enter to view"; return end
  for line in (patch .. "\n"):gmatch("([^\n]*)\n") do
    if #lines == 2000 then table.insert(lines, "… preview truncated"); break end
    table.insert(lines, rex.text.truncate(line, 1024, "…"))
  end
end

local function refresh(self)
  local s = self.state
  local selected = s.files[s.row]
  s.files, s.row, s.filters, s.trees = {}, 1, {}, nil
  self.cache.lines, s.message = {}, "Reading Git changes…"
  local root, err = git(s, "rev-parse", "--show-toplevel")
  if not root then s.message = err; return end
  s.root = root
  -- As in file-viewer, inspecting a checkout must not launch its filters.
  local keys, config_error = git(s, "config", "--includes", "--null", "--name-only", "--list")
  if not keys then s.message = config_error; return end
  for key in keys:gmatch("[^%z]+") do
    local kind = key:match("^filter%..+%.([^.]+)$")
    if kind == "clean" or kind == "smudge" or kind == "process" or kind == "required" then
      if key:find("=", 1, true) then s.message = "Unsafe Git filter name"; return end
      table.insert(s.filters, "-c")
      table.insert(s.filters, key .. (kind == "required" and "=false" or "="))
    end
  end
  local status, failure = git(s, "status", "--porcelain=v1", "-z", "-uall", "--ignore-submodules=all")
  if not status then s.message = failure; return end
  s.base, s.label = "HEAD", "HEAD"
  local files = records(status, true)
  if not git(s, "rev-parse", "--verify", "HEAD") then
    local empty, problem = git(s, "hash-object", "-t", "tree", "--stdin")
    if not empty then s.message = problem; return end
    s.base, s.label = empty, "Initial changes"
  elseif not s.head then
    for _, branch in ipairs({ "main", "master", "origin/main", "origin/master" }) do
      local base = git(s, "merge-base", branch, "HEAD")
      if base then
        local delta, problem = diff(s, "--name-status", "-z", base, "--")
        if not delta then s.message = problem; return end
        s.base, s.label = base, branch .. " merge base"
        local tracked = records(delta, false)
        for _, file in ipairs(files) do
          if file.mark == "?" then table.insert(tracked, file) end
        end
        files = tracked
        break
      end
    end
  end
  s.files = files
  if selected then
    for i, file in ipairs(files) do if file.path == selected.path then s.row = i end end
  end
  preview(self)
end

-- Preview.2 exposes rex.fs to scripts but not to block plugins.
local function realpath(path)
  return (rex.fs and rex.fs.realpath and rex.fs.realpath(path)) or path
end

local function agent(session, id)
  local function call(method)
    return rex.call("com.superlogical.terminal." .. method, { session_id = session, block_id = id, args = {} }) or {}
  end
  local best
  for _, record in ipairs(call("program_status").records or {}) do
    local state = record.state
    if state and state ~= "" then
      if not rank[state] then state = "idle" end
      if rank[state] > (rank[best] or 0) then best = state end
    end
  end
  if not best then return end
  local cwd = (call("process").foreground or {}).cwd
  if not cwd or cwd == "" then
    cwd = (call("pwd").pwd or ""):match("^file://[^/]*(/.*)$")
    if not cwd then return end
    cwd = cwd:gsub("%%(%x%x)", function(hex) return string.char(tonumber(hex, 16)) end)
  end
  return realpath(cwd), best
end

local function worktrees(self)
  local s = self.state
  if s.trees then s.trees = nil; return end
  local data, err = git(s, "worktree", "list", "--porcelain", "-z")
  if not data then s.message = err; return end
  local trees, current = {}, 1
  for entry in data:gmatch("(.-)%z%z") do
    local path = entry:match("^worktree ([^%z]+)")
    if path and not entry:find("%zbare") and not entry:find("%zprunable") then
      path = realpath(path)
      table.insert(trees, { path = path, branch = entry:match("%zbranch refs/heads/([^%z]+)") or "detached" })
      if path == s.root then current = #trees end
    end
  end
  local view = rex.session.view({})
  -- Preview.2 rejects terminal methods on an unattached control stream.
  if view then rex.call("session.attach", { session_id = view.session_id }) end
  local blocks = rex.session.list_blocks({})
  for _, block in ipairs(view and blocks and blocks.blocks or {}) do
    if block.block_id ~= self.id and block.flavor == "com.superlogical.terminal.shell"
        and (not block.placement or block.placement == "placed") then
      local cwd, state = agent(view.session_id, block.block_id)
      local match
      for _, tree in ipairs(trees) do
        if cwd and (cwd .. "/"):sub(1, #tree.path + 1) == tree.path .. "/"
            and (not match or #tree.path > #match.path) then match = tree end
      end
      if match and rank[state] > (rank[match.state] or 0) then match.state = state end
    end
  end
  local high, preferred = 0, nil
  for i, tree in ipairs(trees) do
    local score = rank[tree.state] or 0
    if score > high then high, preferred = score, i
    elseif score == high then preferred = nil end
  end
  s.trees, s.choice = trees, preferred or current
end

function Changes:create()
  self.state.root = self.options.path or (rex.fs and rex.fs.home_dir()) or os.getenv("HOME")
  self.state.files, self.state.row = {}, 1
  refresh(self)
end

local function move(self, step)
  local s = self.state
  if s.trees then s.choice = math.max(1, math.min(#s.trees, s.choice + step)); return end
  local row = s.row + step
  if s.files[row] then s.row = row; preview(self) end
end

local function method(name, title, keys, run)
  Changes.methods[name] = { title = title, args = {}, run = run }
  -- Method-level default keys are ignored before preview.4.
  for _, key in ipairs(type(keys) == "string" and { keys } or keys) do Changes.keys[key] = run end
end
method("next_file", "Next", { "j", "down", "]" }, function(self) move(self, 1) end)
method("previous_file", "Previous", { "k", "up", "[" }, function(self) move(self, -1) end)
method("worktrees", "Switch worktree", "W", worktrees)
method("refresh", "Refresh", "r", refresh)
method("baseline", "Toggle baseline", "b", function(self)
  self.state.head = not self.state.head
  refresh(self)
end)
method("browse", "Browse files", "f", function(self)
  local result, err = rex.session.new_split({
    anchor_id = self.id, direction = "horizontal", side = "after", focus = true,
    layout = rex.layout.block({ flavor = "com.superlogical.fs.browser", options = { working_dir = self.state.root } }),
  })
  if err then self.state.message = tostring(err) end
  return result
end)
method("select", "View file or switch worktree", "enter", function(self)
  local s = self.state
  if s.trees then
    if s.trees[s.choice] then s.root = s.trees[s.choice].path end
    refresh(self)
    return
  end
  local file = s.files[s.row]
  if not file or file.mark == "D" then return end
  local result, err = rex.session.open_items({ items = { { kind = "file", path = s.root .. "/" .. file.path } } })
  if err then s.message = tostring(err) end
  return result
end)
method("scroll_down", "Scroll diff down", "J", function(self)
  local s = self.state
  s.offset = math.max(0, math.min(#(self.cache.lines or {}) - 1, (s.offset or 0) + 5))
end)
method("scroll_up", "Scroll diff up", "K", function(self)
  self.state.offset = math.max(0, (self.state.offset or 0) - 5)
end)

local bold = rex.tui.style({ bold = true })
local add = rex.tui.style({ fg = "#60e5b4" })
local remove = rex.tui.style({ fg = "#ff8295" })
local accent = rex.tui.style({ fg = "#87caff", bold = true })
local function plain(text) return text end
local colors = { ["+"] = add, ["-"] = remove, ["@"] = accent, A = add, D = remove, M = accent }

function Changes:draw(frame)
  local s, width, height = self.state, frame.width, frame.height
  local function line(y, style, text)
    if y > 0 and y <= height then frame:print(1, y, style(rex.text.truncate(text:gsub("%c", " "), width))) end
  end
  local rows, cursor = s.trees or s.files, s.trees and s.choice or s.row
  local count = math.max(1, math.min(#rows, s.trees and height - 2 or math.floor(height / 3)))
  local first = math.max(1, cursor - count + 1)
  local title = (s.label or "Git") .. " · " .. #rows .. (#rows == 1 and " change" or " changes") .. " · "
  local root = rex.text.truncate_left(s.root, math.max(1, width - rex.text.width(title)), "…")
  line(1, bold, s.trees and "Switch worktree" or title .. root)
  for i = first, math.min(#rows, first + count - 1) do
    local row = rows[i]
    local label = s.trees and (row.state or "–") .. "  " .. row.branch .. "  " or row.mark .. "  "
    line(i - first + 2, i == cursor and bold or colors[row.mark] or plain,
      (i == cursor and "› " or "  ") .. label .. rex.text.truncate_left(row.path, math.max(1, width - rex.text.width(label) - 2), "…"))
  end
  if s.trees then line(height, accent, "j/k move   Enter switch   W back"); return end
  if s.message or not self.cache.lines then
    line(count + 3, plain, s.message or "Press r to refresh")
  else
    for y = count + 3, height - 1 do
      local text = self.cache.lines[s.offset + y - count - 2]
      if not text then break end
      line(y, colors[text:sub(1, 1)] or plain, text)
    end
  end
  line(height, accent, width < 67 and "j/k move  Enter view  W trees  f browse  b base  r refresh" or
    "j/k move  Enter view  W trees  f browse  b base  r refresh  J/K diff")
end
