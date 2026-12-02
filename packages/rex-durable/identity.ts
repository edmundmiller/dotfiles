import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { existsSync, renameSync, rmSync, writeFileSync } from "node:fs";

// A changed session or selected branch makes the launch argv stale. Disable
// automatic recovery instead of restoring a different conversation or branch.
export default function identity(pi: Pick<ExtensionAPI, "on">) {
  const expected = process.env.REX_DURABLE_TRANSCRIPT;
  if (!expected) return;
  const active = `${expected}.active`;
  const disabled = `${expected}.disabled`;
  function invalidate() {
    writeFileSync(disabled, "session or branch changed\n", { mode: 0o600 });
    rmSync(active, { force: true });
  }
  pi.on("session_start", (_event, ctx) => {
    if (ctx.mode !== "tui" || ctx.sessionManager.getSessionFile() !== expected) {
      invalidate();
    } else if (!existsSync(disabled)) {
      writeFileSync(`${active}.tmp`, expected, { mode: 0o600 });
      renameSync(`${active}.tmp`, active);
    }
  });
  pi.on("session_before_switch", invalidate);
  pi.on("session_before_fork", invalidate);
  pi.on("session_before_tree", invalidate);
}
