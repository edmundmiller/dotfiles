import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { randomUUID } from "node:crypto";
import { mkdirSync, rmSync } from "node:fs";
import { createServer } from "node:net";
import { homedir } from "node:os";
import { join } from "node:path";

/** Accept a single voice message without emulating terminal keys or answering dialogs. */
export default function rexVoice(pi: ExtensionAPI) {
  const block = process.env.REX_BLOCK;
  if (!block) return;
  const directory = join(homedir(), ".cache/rex-voice");
  const path = join(directory, `${process.pid}.sock`);
  let stop: (() => void) | undefined;
  pi.on("session_start", (_, ctx) => {
    stop?.();
    if (!ctx.hasUI) return;
    mkdirSync(directory, { recursive: true, mode: 0o700 });
    rmSync(path, { force: true });
    const session = ctx.sessionManager.getSessionId();
    const file = ctx.sessionManager.getSessionFile();
    let token: string | undefined;
    let timer: NodeJS.Timeout | undefined;
    function cancel() {
      clearTimeout(timer);
      if (token) ctx.ui.setStatus("rex-voice", undefined);
      token = undefined;
    }
    const server = createServer({ allowHalfOpen: true }, (socket) => {
      let data = "";
      socket.setTimeout(2000, () => socket.destroy());
      socket.on("error", () => socket.destroy());
      socket.setEncoding("utf8").on("data", (part) => {
        data += part;
        if (data.length > 16384) socket.destroy();
      });
      socket.on("end", () => {
        try {
          const request = JSON.parse(data);
          if (request.block !== block) return;
          if (request.file ? request.file !== file : file?.includes("/rex/spaces/")) return;
          if (request.action === "identify") {
            socket.write("pi");
            return;
          }
          if (request.action === "cancel" && token === request.token) return cancel();
          if (
            !ctx.isIdle() ||
            ctx.hasPendingMessages() ||
            ctx.ui.getEditorText() ||
            ctx.sessionManager.getSessionId() !== session ||
            ctx.sessionManager.getSessionFile() !== file
          )
            return;
          if (request.action === "start") {
            cancel();
            token = randomUUID();
            timer = setTimeout(cancel, 90000);
            ctx.ui.setStatus("rex-voice", "Dictating · say Send or Cancel");
            socket.write(token);
          } else if (
            request.action === "send" &&
            token &&
            request.token === token &&
            request.text?.trim() &&
            request.text.length <= 12000
          ) {
            cancel();
            pi.sendUserMessage(`Voice dictation (not an approval): ${request.text}`);
            socket.write("sent");
          }
        } catch {
          // Malformed requests and stale extension contexts cannot submit.
        } finally {
          socket.end();
        }
      });
    });
    server.on("error", () => ctx.ui.notify("Rex Voice unavailable", "warning"));
    server.listen(path).unref();
    stop = () => {
      cancel();
      server.close();
    };
  });
  pi.on("session_shutdown", () => {
    stop?.();
    stop = undefined;
  });
}
