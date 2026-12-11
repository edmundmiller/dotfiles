# Unslop provenance

Vendored from Cursor pstack unslop:
https://github.com/cursor/plugins/blob/e8d856f0273b42ebafe0ec3546bd645709e7c1b0/pstack/skills/unslop/SKILL.md

To refresh, copy upstream `pstack/skills/unslop/SKILL.md` from a newer commit,
restore `metadata.source`, `metadata.pin` and `metadata.tweet`, keep the
`This checkout` section, and update the pin and source URL here and in the
skill (also the expected hash in the test). Then run
`python3 scripts/validate_skills.py skills/catalog/unslop` and
`python3 -m unittest tests.test_agent_instruction_wiring`.
