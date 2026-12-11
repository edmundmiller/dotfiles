# Critique

Pin and patch updates follow `nix-package-patching`. Regenerate the lock and
`npmDepsHash` from the fully patched tree, never from the fork. Patches with
binary or rename changes need Git-aware application, not plain `patch`.

Keep Pi ACP review support, the direct JSONL fallback for sessions ACP cannot
load, and `--no-ext-diff` so Git output stays parseable. At runtime `pi-acp`
must be in the user environment.

`public/` font assets are runtime inputs for PDF and image generation. Do not
treat them as disposable build artifacts.

Build the package after pin, lock, patch, or wrapper changes. Run a PDF or image
smoke check when fonts or the production dependency closure change.
