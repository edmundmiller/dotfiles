# Shared agent configuration

Keep `core.md` to cross-runtime invariants; procedures belong in skills or
scoped guides. Do not copy unslop rules into `core.md`, and do not add
predefined subagent roles.

Check: `python3 -m unittest tests.test_agent_instruction_wiring tests.test_agent_response_contract`.
