-- Run with Kickstart: nvim --headless -i NONE +'luafile config/nvim/tests/leader_test.lua'
local function check_workspace()
  local root = vim.fn.tempname()
  local child = root .. '/nested'
  for _, dir in ipairs { root, child } do
    assert(vim.system({ 'git', 'init', '-q', dir }):wait().code == 0)
  end
  vim.cmd.edit(root .. '/first')
  require('custom.workspace').open(root)
  local first = vim.api.nvim_get_current_buf()
  vim.cmd.edit(child .. '/other')
  local other = vim.api.nvim_get_current_buf()
  vim.cmd.edit(root .. '/last')
  local last = vim.api.nvim_get_current_buf()
  vim.cmd.normal ' bp'
  vim.fn.assert_equal(first, vim.api.nvim_get_current_buf(), 'Previous project buffer')
  vim.cmd.normal ' bb'
  local prompt = vim.api.nvim_get_current_buf()
  local picker = require('telescope.actions.state').get_current_picker(prompt)
  vim.fn.assert_equal({ first, last }, vim.tbl_map(function(e) return e.bufnr end, picker.finder.results), 'Project picker')
  require('telescope.actions').close(prompt)

  vim.api.nvim_set_current_buf(other)
  vim.cmd.normal ' gg'
  assert(vim.wait(3000, function() return vim.bo.filetype == 'NeogitStatus' end), 'No Git status')
  vim.fn.assert_equal(child, vim.fn.getcwd(), 'Git status for the current file')
  vim.fn.assert_equal(root, vim.t.project_root, 'Keep the tab bound to its project')
end

local function check()
  for _, mode in ipairs { 'n', 'x' } do
    for _, map in ipairs(vim.api.nvim_get_keymap(mode)) do
      if vim.startswith(map.lhs, ' ') then
        for i = 2, #map.lhs - 1 do
          local prefix = map.lhs:sub(1, i)
          local action = vim.fn.maparg(prefix, mode, false, true)
          assert(vim.tbl_isempty(action) or action.desc == 'which-key-trigger', prefix .. ' shadows ' .. map.lhs)
        end
      end
    end
  end

  for _, keys in ipairs {
    'bb', 'bB', 'cf', 'cx', 'ff', 'fr', 'fs', 'gg', 'nf', 'pa', 'pb', 'pf', 'pp',
    'qq', 'ss', 'sp', 'xl', 'xq', '<Tab>.', '<Tab>]', '<Tab>[', '<Tab>d',
  } do
    assert(vim.fn.maparg(' ' .. keys, 'n') ~= '', 'Missing Space ' .. keys)
  end
  assert(vim.fn.maparg(' cf', 'x') ~= '', 'Missing visual format')

  assert(vim.g.maplocalleader == ' m')
  vim.cmd 'setfiletype nextflow'
  assert(vim.fn.maparg(' mrr', 'n', false, true).buffer == 1)
  for _, key in ipairs { 'rr', 'rl', 'rt' } do
    local rhs = vim.fn.maparg(' m' .. key, 'n', false, true).rhs
    vim.fn.assert_true(rhs:find('%:S', 1, true) ~= nil, 'Unquoted filename: ' .. rhs)
  end
  vim.cmd 'enew'
  vim.cmd 'setfiletype markdown'
  assert(vim.fn.maparg(' mr', 'n', false, true).buffer == 1)
  assert(vim.fn.maparg(' mrr', 'n') == '', 'Nextflow leaked into Markdown')
  require('custom.plugins.obsidian')[1].opts.callbacks.enter_note { bufnr = vim.api.nvim_get_current_buf() }
  for _, key in ipairs { ' ml', ' ol' } do
    vim.fn.assert_equal('', vim.fn.maparg(key, 'n'), 'Link requires a selection: ' .. key)
    assert(vim.fn.maparg(key, 'x') ~= '', 'Missing visual link: ' .. key)
  end
  vim.cmd 'enew'
  assert(vim.fn.maparg(' mr', 'n') == '', 'Markdown leaked into an empty buffer')
  check_workspace()
  assert(#vim.v.errors == 0, table.concat(vim.v.errors, '\n'))
end

vim.api.nvim_create_autocmd('VimEnter', {
  once = true,
  callback = vim.schedule_wrap(function()
    local ok, err = pcall(check)
    if not ok then
      print(err)
      vim.cmd 'cquit'
    end
    vim.cmd 'qa!'
  end),
})
