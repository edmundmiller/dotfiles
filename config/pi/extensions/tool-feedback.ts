import type {
  ExtensionAPI,
  ToolResultEvent,
  ToolResultEventResult,
} from "@earendil-works/pi-coding-agent";
import { randomUUID } from "node:crypto";
import { writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { Type } from "typebox";
import { Value } from "typebox/value";

const shellOutput = Type.Object({
  output: Type.String(),
  truncated: Type.Optional(Type.Boolean()),
});
const shellLog = Type.Object({ fullOutputPath: Type.String() });
const editPreview = Type.Object({ diff: Type.String() });
const imageInput = Type.Object({ path: Type.String() });

function bashFeedback(event: ToolResultEvent, text: string): ToolResultEventResult | undefined {
  const { details, structuredContent } = event;
  if (!Value.Check(shellOutput, structuredContent)) return;
  const output = structuredContent.output;

  let path: string;
  let status: string;
  if (details) {
    if (!Value.Check(shellLog, details)) return;
    path = details.fullOutputPath;
    const marker = `Full output: ${path}]`;
    const index = text.lastIndexOf(marker);
    if (index < 0) return;
    status = text.slice(index + marker.length);
  } else {
    // Only persist complete, unmodified Pi output. A previous handler may have redacted it.
    if (structuredContent.truncated !== false || !text.startsWith(output)) return;
    if (output.length <= 12000 && !/\r[^\r\n]/.test(output)) return;
    status = text.slice(output.length);
    path = join(tmpdir(), `pi-bash-${randomUUID()}.log`);
    try {
      writeFileSync(path, output, { flag: "wx", mode: 0o600 });
    } catch {
      // Never discard output if the full log would be unavailable.
      return;
    }
  }

  // A bare carriage return overwrites a progress frame; CRLF is a line ending.
  const clean = output.replace(/(^|\n)[^\n]*\r(?=[^\r\n])/g, "$1");
  const preview =
    clean.length <= 12000
      ? clean
      : `${clean.slice(0, 4000)}\n[... omitted ...]\n${clean.slice(-8000)}`;
  return {
    content: [{ type: "text", text: `${preview}\n\n[Full output: ${path}]${status}` }],
    details: details ?? { fullOutputPath: path },
    structuredContent,
  };
}

export function toolFeedback(event: ToolResultEvent): ToolResultEventResult | undefined {
  // Nested tools feed scripts like codemode, where extra prose changes the result.
  if (event.parentToolCallId) return;
  const { content, details, structuredContent } = event;
  const first = content[0];
  if (first?.type !== "text") return;

  let text: string;
  if (
    event.toolName === "edit" &&
    !event.isError &&
    first.text.startsWith("Successfully replaced ")
  ) {
    if (!Value.Check(editPreview, details)) return;
    const diff = details.diff;
    if (!diff || first.text.includes(diff)) return;
    const changes = diff
      .split("\n")
      .filter((line) => /^[+-]/.test(line))
      .join("\n");
    if (!changes) return;
    const preview =
      changes.length <= 1000
        ? changes
        : `${changes.slice(0, 490)}\n[Diff truncated]\n${changes.slice(-490)}`;
    text = `${first.text}\n${preview}`;
  } else if (
    event.toolName === "read" &&
    !event.isError &&
    content.some((part) => part.type === "image")
  ) {
    if (!Value.Check(imageInput, event.input) || !first.text.startsWith("Read image file ["))
      return;
    text = `Image ${JSON.stringify(event.input.path)} ${first.text.slice("Read image file ".length)}`;
  } else if (event.toolName === "bash" && content.length === 1) {
    return bashFeedback(event, first.text);
  } else {
    return;
  }

  return { content: [{ type: "text", text }, ...content.slice(1)], structuredContent };
}

export default function (pi: ExtensionAPI) {
  pi.on("tool_result", toolFeedback);
}
