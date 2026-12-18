local root = assert(arg[1]) .. "/rex/"
local bindings = {}
rex = {
  action = function() end,
  bind = function(key, action) bindings[key] = action end,
}
assert(loadfile(root .. "annotate.lua"))("module").setup { key = "ctrl+s>o", bookmarks_key = false }
assert(vim.deep_equal(bindings, { ["ctrl+s>o"] = "annotate_open" }))

local function check_copy_only()
  assert(vim.fn.maparg("<C-CR>", "n") == "")
  assert(vim.fn.maparg("<S-CR>", "n") == "")
end

local copied
local view = dofile(root .. "annotate_view.lua")
view.pick_replies({ { text = "old" }, { text = "alpha beta" } }, { block_id = "b", summary = false }, {
  copy = function(text) copied = text end,
})
check_copy_only()
vim.fn.feedkeys(vim.keycode("<CR>"), "xt")
check_copy_only()
vim.fn.feedkeys(vim.keycode("gg0v4l<CR>keep this<CR>p"), "xt")
check_copy_only()
vim.fn.feedkeys("y", "xt")
assert(copied and copied:find("> alpha\n", 1, true) and copied:find("keep this", 1, true), copied)
