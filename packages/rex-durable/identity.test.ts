import { expect, test } from "bun:test";
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import identity from "./identity.js";

test("session and branch changes revoke recovery, including after extension reload", () => {
  const directory = mkdtempSync(join(tmpdir(), "rex-durable-identity-"));
  const previous = process.env.REX_DURABLE_TRANSCRIPT;
  try {
    const path = join(directory, "session.jsonl");
    process.env.REX_DURABLE_TRANSCRIPT = path;
    for (const event of ["session_before_switch", "session_before_fork", "session_before_tree"]) {
      rmSync(`${path}.disabled`, { force: true });
      const handlers = new Map<string, (...args: any[]) => void>();
      const pi = {
        on: (name: string, handler: (...args: any[]) => void) => handlers.set(name, handler),
      };
      identity(pi);
      const context = { mode: "tui", sessionManager: { getSessionFile: () => path } };
      handlers.get("session_start")!({}, context);
      expect(readFileSync(`${path}.active`, "utf8")).toBe(path);
      handlers.get(event)!();
      expect(existsSync(`${path}.active`)).toBe(false);
      identity(pi);
      handlers.get("session_start")!({}, context);
      expect(existsSync(`${path}.active`)).toBe(false);
    }
  } finally {
    if (previous === undefined) delete process.env.REX_DURABLE_TRANSCRIPT;
    else process.env.REX_DURABLE_TRANSCRIPT = previous;
    rmSync(directory, { recursive: true, force: true });
  }
});
