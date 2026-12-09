"""Remove the retired Luna/Terra/Sol worker routing from a live Codex config.

config.toml is a writable seed, so machines bootstrapped before the worker
agents were removed still carry instructions that name them. Only the exact
text the template shipped is removed; edited copies are left alone.
"""

import pathlib
import sys

RETIRED = (
    '\nDelegation defaults:\n- Keep Sol as the primary coordinator and final decision-maker.\n- Delegate the smallest useful set of independent work: Luna for narrow or mechanical tasks, Terra for material judgment, and Sol review only when high risk warrants it. Do not delegate recursively.\n- Treat worker reports as claims. The primary waits for workers, inspects their changes, reruns relevant verification, and decides whether the requested outcome is complete.\n',
    'default_subagent_model = "gpt-5.6-luna"\ndefault_subagent_reasoning_effort = "max"\n',
)

path = pathlib.Path(sys.argv[1])
try:
    text = path.read_text(encoding="utf-8")
except OSError:
    raise SystemExit(0)

updated = text
for retired in RETIRED:
    updated = updated.replace(retired, "")

if updated != text:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(updated, encoding="utf-8")
    tmp.replace(path)
