# Config sources

- Pass raw values to argv APIs; escape only for the parser that reads the text.
- Validate external JSON fields; a TypeScript cast is not validation. Tell
  malformed state from empty state before destructive or authorization
  decisions, and keep atomic writes when replacing owned state.
- A source check does not prove a writable bootstrap or live app adopted the
  value (Claude and Herdr bootstraps are writable).
