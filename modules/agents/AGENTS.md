# Agent modules

Runtime-specific packages and wiring belong in `modules.agents.<runtime>`;
shared instruction sources live in `config/agents/` and skills in
`skills/catalog/`.

`pi-runtime-drift` only warns about mutable state; it neither repairs it nor
blocks pushes. Repair only when authorized, with the relevant rebuild/update
command.

Use the runtime's nested guide and run `hey check modules/agents/<runtime>`.
Changes to shared installation or discovery in `default.nix` require checking
all affected runtimes rather than one runtime's focused test.
