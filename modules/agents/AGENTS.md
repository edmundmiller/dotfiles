# Agent modules

`default.nix` installs shared agent CLI tools. Runtime-specific packages and
wiring belong in `modules.agents.<runtime>`; shared instruction sources live in
`config/agents/` and skills in `skills/catalog/`.

Native Herdr uses OSC 7501 agent status. Its shell module removes old socket
hooks for enabled runtimes without changing native reporting or session state.

`pi-runtime-drift` is a warning-only, read-only check of mutable state. It neither repairs state nor blocks pushes.
Authorized repairs use the relevant rebuild/update command.

`modules.agents.exo.enable` installs the Exo CLI for isolated agent environments.
Plannotator owns its gated Inbox integrations; Codex
uses local Inbox MCP, never the global Stop hook that interrupts normal responses.
`callstack-diff skill` prints that tool's version-matched instructions.

Use the runtime's nested guide and run `hey check modules/agents/<runtime>`.
Changes to shared installation or discovery in `default.nix` require checking
all affected runtimes rather than one runtime's focused test.
