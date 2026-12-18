---
name: using-hypr-computer
description: Drives Meshify’s isolated desktop for native GUI tasks or explicit screen handoffs only.
---

Hypr Computer cannot access existing Hyprland windows. If the task needs one or the agent screen lacks the required login, stop and ask the user to complete that step. Retry only after the session changes. Never send input to the user's desktop.

Find `hypr-computer` via Amp’s `tool_search`. Use `launch_app` or `open_url` on the agent screen. Inspect before acting and verify afterward using returned images or `controls`. Request a `screenshot` only for missing visual evidence.

For sign-in, the user presses Super+0 and clicks the agent screen, then presses Escape twice to return control. If tools are missing, run `hypr-computer check` and check the client's MCP connection.
