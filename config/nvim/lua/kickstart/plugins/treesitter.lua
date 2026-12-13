-- Inspect the runtime before lazy adds plugin directories. Bundled parsers
-- vary by distribution and version (0.13 adds diff).
local bundled = vim.tbl_map(function(path)
  return vim.fn.fnamemodify(path, ':t:r')
end, vim.api.nvim_get_runtime_file('parser/*.so', true))

return {
  { -- Highlight, edit, and navigate code
    'nvim-treesitter/nvim-treesitter',
    build = ':TSUpdate',
    config = function(plugin, opts)
      -- Prefer matching runtime queries. The legacy Markdown injection
      -- directive expects a single node, but Nvim 0.12+ passes a list.
      vim.opt.rtp:remove(plugin.dir)
      vim.opt.rtp:append(plugin.dir)
      require('nvim-treesitter.configs').setup(opts)
    end,
    -- [[ Configure Treesitter ]] See `:help nvim-treesitter`
    opts = {
      ensure_installed = { 'bash', 'c', 'diff', 'html', 'lua', 'luadoc', 'markdown', 'markdown_inline', 'query', 'vim', 'vimdoc' },
      ignore_install = bundled,
      -- Autoinstall languages that are not installed
      auto_install = true,
      highlight = {
        enable = true,
        -- Some languages depend on vim's regex highlighting system (such as Ruby) for indent rules.
        --  If you are experiencing weird indenting issues, add the language to
        --  the list of additional_vim_regex_highlighting and disabled languages for indent.
        additional_vim_regex_highlighting = { 'ruby' },
      },
      indent = { enable = true, disable = { 'ruby' } },
    },
    -- There are additional nvim-treesitter modules that you can use to interact
    -- with nvim-treesitter. You should go explore a few and see what interests you:
    --
    --    - Incremental selection: Included, see `:help nvim-treesitter-incremental-selection-mod`
    --    - Show your current context: https://github.com/nvim-treesitter/nvim-treesitter-context
    --    - Treesitter + textobjects: https://github.com/nvim-treesitter/nvim-treesitter-textobjects
  },
}
-- vim: ts=2 sts=2 sw=2 et
