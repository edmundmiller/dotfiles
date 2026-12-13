-- Run with Kickstart: nvim --headless -i NONE +'luafile config/nvim/tests/leader_test.lua'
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
  vim.cmd 'enew'
  vim.cmd 'setfiletype markdown'
  assert(vim.fn.maparg(' mr', 'n', false, true).buffer == 1)
  assert(vim.fn.maparg(' mrr', 'n') == '', 'Nextflow leaked into Markdown')
  vim.cmd 'enew'
  assert(vim.fn.maparg(' mr', 'n') == '', 'Markdown leaked into an empty buffer')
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
