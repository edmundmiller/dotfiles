return {
  'NeogitOrg/neogit',
  dependencies = { 'nvim-lua/plenary.nvim', 'nvim-telescope/telescope.nvim' },
  cmd = 'Neogit',
  opts = { kind = 'split' },
  keys = {
    {
      '<leader>gg',
      function()
        require('neogit').open { cwd = require('custom.workspace').root(), no_expand = true }
      end,
      desc = 'Magit-style status',
    },
  },
}
