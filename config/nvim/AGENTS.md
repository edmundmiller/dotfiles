# Neovim

Runtime config is Nix-managed.

Extension seams:

- conform.nvim: `opts.formatters_by_ft` deep-merges.
- nvim-lint: Kickstart uses `config`, so use `init` + a `FileType` autocmd rather
  than an `opts` merge.
- Treesitter: an `opts` function can call `get_parser_configs()`.
- mason-tool-installer takes Mason package names, not lspconfig server names.

Startup smoke check:

```sh
nvim --headless +"lua vim.defer_fn(function() vim.cmd('qa!') end, 5000)"
```

The smoke check covers loading only. Filetype, formatter, linter, and LSP
changes need a representative buffer: inspect `vim.bo.filetype`,
`require('conform').list_formatters(0)`, or `require('lint').linters_by_ft`
for the changed seam.
