-- [[ Basic Keymaps ]]
--  See `:help vim.keymap.set()`

-- Clear highlights on search when pressing <Esc> in normal mode
--  See `:help hlsearch`
vim.keymap.set('n', '<Esc>', '<cmd>nohlsearch<CR>')

local workspace = require 'custom.workspace'
vim.keymap.set('n', '<leader>bl', '<C-^>', { desc = 'Last buffer' })
vim.keymap.set('n', '<leader>bn', function() workspace.cycle(1) end, { desc = 'Next project buffer' })
vim.keymap.set('n', '<leader>bp', function() workspace.cycle(-1) end, { desc = 'Previous project buffer' })
vim.keymap.set('n', '<leader>bk', '<cmd>bdelete<CR>', { desc = 'Kill buffer' })
vim.keymap.set('n', '<leader>cx', vim.diagnostic.setloclist, { desc = 'List buffer diagnostics' })
vim.keymap.set('n', '<leader>fs', '<cmd>write<CR>', { desc = 'Save file' })
vim.keymap.set('n', '<leader>qq', '<cmd>qa<CR>', { desc = 'Quit all' })
vim.keymap.set('n', '<leader>w', '<C-w>', { remap = true, desc = 'Window' })
vim.keymap.set('n', '<leader>xl', '<cmd>lopen<CR>', { desc = 'Location list' })
vim.keymap.set('n', '<leader>xq', '<cmd>copen<CR>', { desc = 'Quickfix list' })

vim.keymap.set('n', '<leader>pp', workspace.choose, { desc = 'Switch project' })
vim.keymap.set('n', '<leader>pa', function()
  vim.ui.input({ prompt = 'Project directory: ', completion = 'dir' }, workspace.open)
end, { desc = 'Open project directory' })
vim.keymap.set('n', '<leader><Tab>.', workspace.switch, { desc = 'Switch workspace' })
vim.keymap.set('n', '<leader><Tab>n', '<cmd>tabnew<CR>', { desc = 'New workspace' })
vim.keymap.set('n', '<leader><Tab>d', '<cmd>tabclose<CR>', { desc = 'Close workspace' })
vim.keymap.set('n', '<leader><Tab>`', '<cmd>tabnext #<CR>', { desc = 'Last workspace' })
vim.keymap.set('n', '<leader><Tab>]', '<cmd>tabnext<CR>', { desc = 'Next workspace' })
vim.keymap.set('n', '<leader><Tab>[', '<cmd>tabprevious<CR>', { desc = 'Previous workspace' })
for i = 1, 9 do
  vim.keymap.set('n', '<leader><Tab>' .. i, '<cmd>tabnext ' .. i .. '<CR>', { desc = 'Workspace ' .. i })
end

-- Copy file references and whole selected lines for agents in any terminal.
vim.keymap.set('n', '<leader>yf', function() require('custom.agent_context').copy_reference(false, false) end, { desc = 'Copy repository-relative file:line' })
vim.keymap.set('n', '<leader>yp', function() require('custom.agent_context').copy_reference(true, false) end, { desc = 'Copy absolute file:line' })
vim.keymap.set('x', '<leader>yf', ":<C-u>lua require('custom.agent_context').copy_reference(false, true)<CR>", {
  desc = 'Copy repository-relative file:lines',
  silent = true,
})
vim.keymap.set('x', '<leader>yp', ":<C-u>lua require('custom.agent_context').copy_reference(true, true)<CR>", {
  desc = 'Copy absolute file:lines',
  silent = true,
})
vim.keymap.set('x', '<leader>cc', ":<C-u>lua require('custom.agent_context').copy_codeblock()<CR>", {
  desc = 'Copy selected lines as Markdown code block',
  silent = true,
})

-- Exit terminal mode in the builtin terminal with a shortcut that is a bit easier
-- for people to discover. Otherwise, you normally need to press <C-\><C-n>, which
-- is not what someone will guess without a bit more experience.
--
-- NOTE: This won't work in all terminal emulators. Try your own mapping
-- or just use <C-\><C-n> to exit terminal mode
vim.keymap.set('t', '<Esc><Esc>', '<C-\\><C-n>', { desc = 'Exit terminal mode' })

-- TIP: Disable arrow keys in normal mode
-- vim.keymap.set('n', '<left>', '<cmd>echo "Use h to move!!"<CR>')
-- vim.keymap.set('n', '<right>', '<cmd>echo "Use l to move!!"<CR>')
-- vim.keymap.set('n', '<up>', '<cmd>echo "Use k to move!!"<CR>')
-- vim.keymap.set('n', '<down>', '<cmd>echo "Use j to move!!"<CR>')

-- Navigate Neovim splits without an external multiplexer.
vim.keymap.set('n', '<C-h>', '<C-w>h', { desc = 'Focus left split' })
vim.keymap.set('n', '<C-j>', '<C-w>j', { desc = 'Focus lower split' })
vim.keymap.set('n', '<C-k>', '<C-w>k', { desc = 'Focus upper split' })
vim.keymap.set('n', '<C-l>', '<C-w>l', { desc = 'Focus right split' })

-- Hunk TUI (https://github.com/modem-dev/hunk) — open in a new tab terminal.
-- Named `:Hdiff` to avoid confusion with julienvincent/hunk.nvim (`:DiffEditor`).
vim.api.nvim_create_user_command('Hdiff', function(opts)
  local args = opts.args ~= '' and opts.args or 'diff'
  vim.cmd('tabnew | terminal hunk ' .. args)
  vim.cmd('startinsert')
end, { nargs = '*', desc = 'Open hunk TUI (default: hunk diff)' })

vim.keymap.set('n', '<leader>gh', '<cmd>Hdiff<CR>', { desc = '[G]it [H]unk TUI' })

-- NOTE: Some terminals have colliding keymaps or are not able to send distinct keycodes
-- vim.keymap.set("n", "<C-S-h>", "<C-w>H", { desc = "Move window to the left" })
-- vim.keymap.set("n", "<C-S-l>", "<C-w>L", { desc = "Move window to the right" })
-- vim.keymap.set("n", "<C-S-j>", "<C-w>J", { desc = "Move window to the lower" })
-- vim.keymap.set("n", "<C-S-k>", "<C-w>K", { desc = "Move window to the upper" })

-- [[ Basic Autocommands ]]
--  See `:help lua-guide-autocommands`

-- Highlight when yanking (copying) text
--  Try it with `yap` in normal mode
--  See `:help vim.hl.on_yank()`
vim.api.nvim_create_autocmd('TextYankPost', {
  desc = 'Highlight when yanking (copying) text',
  group = vim.api.nvim_create_augroup('kickstart-highlight-yank', { clear = true }),
  callback = function()
    vim.hl.on_yank()
  end,
})

-- vim: ts=2 sts=2 sw=2 et
