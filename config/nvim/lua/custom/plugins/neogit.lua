return {
  'NeogitOrg/neogit',
  dependencies = { 'nvim-lua/plenary.nvim', 'nvim-telescope/telescope.nvim' },
  cmd = 'Neogit',
  opts = { kind = 'split' },
  keys = {
    {
      '<leader>gg',
      function()
        local repo = vim.bo.buftype == '' and vim.api.nvim_buf_get_name(0) ~= '' and vim.fs.root(0, '.git')
        require('neogit').open { cwd = repo or require('custom.workspace').root(), no_expand = true }
      end,
      desc = 'Magit-style status',
    },
  },
}
