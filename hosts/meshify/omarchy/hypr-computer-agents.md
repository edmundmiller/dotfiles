## GUI tasks on Meshify

- For browser or desktop tasks that need a GUI, use the `hypr-computer` MCP server. `open_url` and `launch_app` open a separate Wayland screen. Inspect it with `controls` or `screenshot` before acting and verify the result there. In Amp, search for `hypr-computer` with `tool_search`.
- Keep input on your agent screen. It cannot show the user's existing Hyprland windows. If the task needs their session, ask before taking control. For a sign-in, let the user take over with Super+0 and a click, then press Escape twice to hand back control.
- If the tools are missing, run `hypr-computer check` and check the client's MCP connection. Don't fall back to typing on the user's desktop.
