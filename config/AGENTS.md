# Config sources

- Pass raw values to subprocess argv APIs; use shell or Ex escaping only when constructing text for that parser. For example, `vim.fn.system` list arguments do not need `fnameescape`.
- Validate fields consumed from external JSON; a TypeScript cast is not validation. Preserve intentional fail-open behavior for optional widgets, but distinguish malformed state from legitimate empty state before a destructive or authorization decision. When replacing owned state, retain atomic writes and cleanup rather than shortening them to direct writes.

Validate source changes with `hey check config/<tool>` and include the owning
module path when deployment wiring changed. A source check does not prove that a
writable bootstrap or live application has adopted the new value; writable
bootstrap exceptions (Claude, Herdr) are documented in their scope.
