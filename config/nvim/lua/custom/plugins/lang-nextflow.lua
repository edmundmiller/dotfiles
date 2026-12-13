-- Nextflow language support: filetype, treesitter, LSP, linter, formatter, keybinds
return {
  -- Nextflow filetype detection + syntax fallback
  { 'LukeGoodsell/nextflow-vim', lazy = false },

  -- Register Nextflow treesitter parser
  {
    'nvim-treesitter/nvim-treesitter',
    opts = function(_, opts)
      local parser_config = require('nvim-treesitter.parsers').get_parser_configs()
      parser_config.nextflow = {
        install_info = {
          url = 'https://github.com/nextflow-io/tree-sitter-nextflow',
          files = { 'src/parser.c', 'src/scanner.c' },
          branch = 'main',
          generate_requires_npm = false,
        },
        filetype = 'nextflow',
      }
      return opts
    end,
  },

  -- Nextflow LSP via vim.lsp.config (nvim 0.11+)
  {
    'neovim/nvim-lspconfig',
    opts = function()
      vim.lsp.config('nextflow_ls', {
        cmd = { vim.fn.expand '~/.local/share/nvim/mason/packages/nextflow-language-server/nextflow-language-server' },
        filetypes = { 'nextflow' },
        root_markers = { 'nextflow.config', '.git' },
        settings = {
          nextflow = {
            formatting = {
              harshilAlignment = true,
              sortDeclarations = true,
              maheshForm = false,
            },
            errorReportingMode = 'warnings',
            files = {
              exclude = { '.git', '.nf-test', 'work', '.nextflow' },
            },
            completion = {
              extended = true,
              maxItems = 50,
            },
            debug = false,
            languageVersion = '25.04',
            telemetry = { enabled = false },
          },
        },
      })
      vim.lsp.enable 'nextflow_ls'
    end,
  },

  -- Ensure nextflow-language-server is installed via mason
  -- NOTE: use mason package name, not lspconfig name, to avoid lspconfig_to_package mapping
  {
    'WhoIsSethDaniel/mason-tool-installer.nvim',
    opts = function(_, opts)
      opts.ensure_installed = opts.ensure_installed or {}
      table.insert(opts.ensure_installed, 'nextflow-language-server')
    end,
  },

  -- Nextflow linter via nvim-lint (register on first nextflow buffer)
  {
    'mfussenegger/nvim-lint',
    init = function()
      vim.api.nvim_create_autocmd('FileType', {
        pattern = 'nextflow',
        once = true,
        callback = function()
          local lint = require 'lint'
          lint.linters_by_ft.nextflow = { 'nextflow_lint' }
          lint.linters.nextflow_lint = {
            cmd = 'nextflow',
            args = { 'lint' },
            stdin = false,
            append_fname = true,
            stream = 'both',
            ignore_exitcode = true,
            parser = require('lint.parser').from_pattern(
              '(%S+):(%d+): (%w+): (.+)',
              { 'file', 'lnum', 'severity', 'message' },
              {
                error = vim.diagnostic.severity.ERROR,
                warning = vim.diagnostic.severity.WARN,
                info = vim.diagnostic.severity.INFO,
              },
              { source = 'nextflow lint' }
            ),
          }
          if vim.fn.executable 'nextflow' == 1 then lint.try_lint() end
        end,
      })
    end,
  },

  -- Nextflow formatter via conform
  {
    'stevearc/conform.nvim',
    opts = {
      formatters_by_ft = {
        nextflow = { 'nextflow_fmt' },
      },
      formatters = {
        nextflow_fmt = {
          command = 'nextflow',
          args = { 'lint', '--format', '$FILENAME' },
          stdin = false,
          require_cwd = false,
        },
      },
    },
  },

  -- Nextflow keybinds
  {
    'folke/which-key.nvim',
    init = function()
      vim.api.nvim_create_autocmd('FileType', {
        pattern = 'nextflow',
        callback = function(event)
          require('which-key').add {
            buffer = event.buf,
            { '<localleader>', group = 'Nextflow' },
            { '<localleader>r', group = 'Run' },
            { '<localleader>rr', '<cmd>!nextflow run %:S<cr>', desc = 'Run script' },
            { '<localleader>rl', '<cmd>!nextflow run %:S -resume<cr>', desc = 'Run with resume' },
            { '<localleader>rt', '<cmd>!nf-test test %:S<cr>', desc = 'Run nf-test' },
            { '<localleader>l', group = 'Log' },
            { '<localleader>ll', '<cmd>!nextflow log<cr>', desc = 'Show log' },
            { '<localleader>lc', '<cmd>!nextflow clean -f<cr>', desc = 'Clean work dir' },
          }
        end,
      })
    end,
  },
}
-- vim: ts=2 sts=2 sw=2 et
