---
name: using-hypr-computer
description: Controls native GUI apps on Meshify. Uses an isolated desktop by default or an existing window on explicit user request.
---

Use the isolated desktop by default. Hypr Computer cannot access existing Hyprland windows. Only send input to the user's desktop when the user explicitly requests control of the target app for the current task. Permission ends on handoff, stop, or task completion.

For authorized desktop input, verify the unlocked local session, focused window (`hyprctl activewindow -j`) and visible target (`grim`) before each action. Stop on session or focus mismatch, unexpected dialogs, authentication prompts, or user takeover. Send one action at a time with `ydotool` and verify the result before continuing. A launch or observation request alone does not authorize input.

Find `hypr-computer` via Amp’s `tool_search`. Use `launch_app` or `open_url` on the agent screen. Inspect before acting and verify afterward using returned images or `controls`. Request a `screenshot` only for missing visual evidence.

For isolated sign-in, the user presses Super+0 and clicks the agent screen, then presses Escape twice to return control. If tools are missing, run `hypr-computer check` and check the client's MCP connection.
