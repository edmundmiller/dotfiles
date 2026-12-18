local M = {}
local api = vim.api

local function root_for(path)
  return vim.fs.root(path, '.git')
    or vim.fs.root(path, { 'flake.nix', 'package.json', 'pyproject.toml', 'Cargo.toml', 'go.mod' })
end

function M.root(tab)
  tab = tab or api.nvim_get_current_tabpage()
  if vim.t[tab].project_root then return vim.t[tab].project_root end
  local win = api.nvim_tabpage_get_win(tab)
  local buf = api.nvim_win_get_buf(win)
  local cwd = vim.fn.getcwd(-1, api.nvim_tabpage_get_number(tab))
  local file = api.nvim_buf_get_name(buf)
  if vim.bo[buf].buftype == '' and file ~= '' then
    return root_for(file) or vim.fs.dirname(file)
  end
  return root_for(cwd) or cwd
end

local function bind(root)
  vim.cmd.tcd(vim.fn.fnameescape(root))
  vim.t.project_root = root
end

function M.files()
  if vim.g.neorex then
    return require('neorex.pick').files { cmd = { 'rg', '--files', '--hidden', '-g', '!.git', '--', M.root() } }
  end
  require('telescope.builtin').find_files { cwd = M.root(), hidden = true, file_ignore_patterns = { '^%.git/' } }
end

function M.contains(root, buf)
  if buf.name == '' or vim.bo[buf.bufnr].buftype ~= '' or not vim.fs.relpath(root, buf.name) then return false end
  return (root_for(buf.name) or root) == root
end

function M.cycle(step)
  local root = M.root()
  local buffers = {}
  for _, buf in ipairs(vim.fn.getbufinfo { buflisted = 1 }) do
    if M.contains(root, buf) then
      table.insert(buffers, buf.bufnr)
    end
  end
  if #buffers == 0 then return end
  local index = vim.fn.index(buffers, api.nvim_get_current_buf())
  if index < 0 and step < 0 then index = 0 end
  api.nvim_set_current_buf(buffers[(index + step) % #buffers + 1])
end

function M.open(dir)
  if not dir or dir == '' then return end
  dir = vim.uv.fs_realpath(vim.fs.abspath(dir))
  if not dir or vim.fn.isdirectory(dir) == 0 then
    vim.notify('Choose an existing project directory', vim.log.levels.WARN)
    return
  end
  local root = root_for(dir) or dir
  if not vim.t.project_root then bind(M.root()) end
  for _, tab in ipairs(api.nvim_list_tabpages()) do
    if M.root(tab) == root then
      api.nvim_set_current_tabpage(tab)
      if not vim.t.project_root then bind(root) end
      if api.nvim_buf_get_name(0) == '' and not vim.bo.modified then M.files() end
      return
    end
  end
  vim.cmd.tabnew()
  bind(root)
  M.files()
end

function M.choose()
  local roots, seen = {}, {}
  local function add(root)
    if root and not seen[root] and vim.fn.isdirectory(root) == 1 then
      seen[root] = true
      table.insert(roots, root)
    end
  end
  add(M.root())
  for _, tab in ipairs(api.nvim_list_tabpages()) do add(M.root(tab)) end
  for _, buf in ipairs(api.nvim_list_bufs()) do
    if vim.bo[buf].buflisted and vim.bo[buf].buftype == '' then add(root_for(buf)) end
  end
  for _, file in ipairs(vim.v.oldfiles) do
    if vim.startswith(file, '/') then add(root_for(file)) end
  end
  vim.ui.select(roots, {
    prompt = 'Switch project',
    format_item = function(root) return vim.fn.fnamemodify(root, ':~') end,
  }, M.open)
end

function M.switch()
  vim.ui.select(api.nvim_list_tabpages(), {
    prompt = 'Switch workspace',
    format_item = function(tab)
      local nr = api.nvim_tabpage_get_number(tab)
      return nr .. '  ' .. vim.fn.fnamemodify(M.root(tab), ':~')
    end,
  }, function(tab)
    if tab then api.nvim_set_current_tabpage(tab) end
  end)
end

return M
