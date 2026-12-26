-- Native UI is called directly from run, never via rex.invoke or pcall.
return function(options)
  local function fail(message) error("Head: " .. message, 0) end
  local function read(path)
    local file, err = io.open(path, "r")
    if not file then fail(tostring(err)) end
    local text = file:read("*a")
    file:close()
    local value, decode_error = rex.json.decode(text)
    if not value then fail(tostring(decode_error)) end
    return value
  end
  local function exec(argv)
    local result, err = rex.exec(argv)
    if not result or not result.ok then fail(err or result.stderr) end
    return result.stdout
  end
  rex.action({
    name = "head_inspect_worker",
    title = "Head: inspect worker",
    category = "Head",
    description = "Inspect process/report state and focus a recorded worker. Navigation only, not acceptance or approval.",
    args = { space = "string?" },
    run = function(ctx, args)
      if not ctx.session_id then fail("open this action in the head's Rex session") end
      if not ctx.client_id then fail("no app client resolved; invoke from the Rex palette or target an app with rex -C CLIENT") end
      local version, version_error = rex.call("server.version", {})
      if not version then fail(tostring(version_error)) end
      if (tonumber(version.api_revision) or 0) < 17 or not rex.ui or not rex.ui.pick then
        fail("native prompts require control API revision 17 and a capable Rex app")
      end
      local roots = {}
      if args.space then
        if args.space:sub(1, 1) ~= "/" then fail("space must be an absolute path") end
        roots[1] = args.space
      else
        local data = os.getenv("XDG_DATA_HOME") or (os.getenv("HOME") .. "/.local/share")
        for path in exec({ "find", data .. "/rex/spaces", "-mindepth", "2", "-maxdepth", "2",
          "-name", "space.json", "-type", "f", "-print0" }):gmatch("[^%z]+") do
          roots[#roots + 1] = path:gsub("/space.json$", "")
        end
      end
      local space, state
      for _, root in ipairs(roots) do
        local candidate = read(root .. "/space.json")
        if candidate.session_id == ctx.session_id then
          if space then fail("multiple spaces record this session; invoke with an explicit space path") end
          space, state = root, candidate
        end
      end
      if not space then fail("no saved head space matches this session; custom roots need an explicit space path") end
      local text = exec({ options.rex, "-S", state.endpoint, "do", options.script, "--args",
        assert(rex.json.encode({ command = "status", space = space, _connected = true })) })
      local snapshot, snapshot_error = rex.json.decode(text)
      if not snapshot then fail(tostring(snapshot_error)) end
      if snapshot.session_id ~= ctx.session_id then fail("head session changed; reopen the picker") end
      local items, tasks = {}, {}
      for _, task in ipairs(snapshot.tasks or {}) do
        if tasks[task.name] then fail("duplicate worker identity in saved state") end
        tasks[task.name] = task
        items[#items + 1] = { id = task.name, title = task.name,
          subtitle = "Process/report state, not task acceptance",
          detail = task.status or "unknown" }
      end
      if #items == 0 then fail("this head has no recorded workers") end
      if #items > 2000 then fail("too many recorded workers for one native picker") end
      local selected, why, detail = rex.ui.pick({ title = "Head: inspect worker", items = items,
        placeholder = "Filter workers", confirm = "Inspect worker" })
      if selected == nil then
        if why == "cancelled" then return end
        fail("worker picker " .. tostring(why) .. (detail and (": " .. detail) or ""))
      end
      local task = tasks[selected]
      if not task then fail("picker returned an unknown worker") end
      local current = read(space .. "/space.json")
      local recorded = read(space .. "/tasks/" .. task.name .. "/task.json")
      if current.session_id ~= ctx.session_id or current.endpoint ~= state.endpoint
        or not task.block_id or recorded.block_id ~= task.block_id or recorded.attempt ~= task.attempt then
        fail("worker identity changed; reopen the picker")
      end
      local blocks, blocks_error = rex.session.list_blocks({ session_id = current.session_id })
      if not blocks then fail("cannot locate recorded worker: " .. tostring(blocks_error)) end
      local window_id
      for _, block in ipairs(blocks.blocks or {}) do
        if block.block_id == task.block_id and block.placement == "placed"
          and type(block.window_id) == "string" and block.window_id ~= "" then
          window_id = block.window_id
        end
      end
      if not window_id then fail("recorded worker block unavailable") end
      -- Server focus alone does not select the app's visible tab. Resolve the
      -- exact block's live window, never a label, tab ordinal or focused pane.
      local focused, focus_error = rex.session.focus_block({ session_id = current.session_id, block_id = task.block_id })
      if not focused then fail("recorded worker block unavailable: " .. tostring(focus_error)) end
      rex.client.queue("session.select", { session_id = current.session_id, window_id = window_id })
      return focused
    end,
  })
end
