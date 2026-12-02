-- Loaded only by the opt-in Nix module. Registering actions starts no watcher.
return function(runner)
  local function action(name, title, mode, preview)
    rex.action({
      name = name,
      title = title,
      category = "rex-durable",
      run = function()
        local argv = { runner, "mode=" .. mode, "palette=true" }
        if preview then
          argv[#argv + 1] = "dry_run=true"
          local command = { "/bin/sh", "-c", [[
            "$@"
            code=$?
            printf '\nDurable preview exited with status %s\n' "$code"
            exit "$code"
          ]], "rex-durable-preview" }
          for _, word in ipairs(argv) do command[#command + 1] = word end
          local window, err = rex.session.new_window({
            window_label = title,
            layout = rex.layout.block({
              flavor = "com.superlogical.terminal.shell",
              options = { command = command, exit = { on_completion = false } },
            }),
          })
          if not window then error(tostring(err), 0) end
          return window
        end
        local handle, err = rex.exec.start(argv, { detach = true })
        if not handle then error(tostring(err), 0) end
      end,
    })
  end
  action("durable_save", "Save Open Programs Now", "save")
  action("durable_preview", "Preview Durable Recovery", "reopen", true)
  action("durable_reopen", "Reopen Saved Conversations", "reopen")
  action("durable_checkpoint", "Pin a Durable Checkpoint", "checkpoint")
  action("durable_repair_preview", "Preview Missing Durable Tabs", "repair", true)
  action("durable_repair", "Repair Missing Durable Tabs", "repair")
end
