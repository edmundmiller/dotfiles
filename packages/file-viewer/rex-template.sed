# Extract the pinned upstream Lua body without compiling its Rust formatter.
/^local FV_BIN = {bin_lua}$/,/^{binds}"#,$/ {
  /^local FV_BIN = /d
  /^{binds}"#,$/d
  s/{{/{/g
  s/}}/}/g
  s/{split_action}/"file_viewer_split"/g
  s/{tab_action}/"file_viewer_tab"/g
  s/{at_action}/"file_viewer_at"/g
  s/{at_tab_action}/"file_viewer_at_tab"/g
  p
}
