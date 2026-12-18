import { expect, test } from "bun:test";
import { readFileSync, statSync, unlinkSync } from "node:fs";
import { Type } from "typebox";
import { Value } from "typebox/value";
import { toolFeedback } from "./tool-feedback";

const base = { type: "tool_result", toolCallId: "1", input: {}, isError: false } as const;

test("only model-facing successful edits gain a bounded diff", () => {
  const edit = {
    ...base,
    toolName: "edit",
    details: { diff: "  4 context\n- 5 old\n+ 5 new\n    ...\n+22 more" },
    content: [{ type: "text" as const, text: "Successfully replaced 1 block(s) in x." }],
  };
  expect(toolFeedback(edit)?.content?.[0]).toEqual({
    type: "text",
    text: `${edit.content[0].text}\n- 5 old\n+ 5 new\n+22 more`,
  });
  expect(toolFeedback({ ...edit, isError: true })).toBeUndefined();
  expect(toolFeedback({ ...edit, parentToolCallId: "codemode" })).toBeUndefined();
  const diff = `-1 ${"x".repeat(1200)}\n+1 replacement`;
  const part = toolFeedback({ ...edit, details: { diff } })?.content?.[0];
  if (part?.type !== "text") throw new Error("missing preview");
  expect(part.text).toContain("[Diff truncated]");
  expect(part.text).toEndWith("+1 replacement");
  expect(part.text.length).toBeLessThanOrEqual(edit.content[0].text.length + 1001);
});

test("labels image data without changing ordinary reads", () => {
  const note = { type: "text" as const, text: "Read image file [image/png]\nresized" };
  const image = { type: "image" as const, mimeType: "image/png", data: "abc" };
  const read = {
    ...base,
    toolName: "read",
    input: { path: "two plots.png" },
    details: undefined,
    content: [note, image],
  };
  expect(toolFeedback(read)?.content).toEqual([
    { type: "text", text: 'Image "two plots.png" [image/png]\nresized' },
    image,
  ]);
  expect(toolFeedback({ ...read, content: [note] })).toBeUndefined();
});

test("truncated bash preserves the first error, tail, log path, exit status and script output", () => {
  const output = "a".repeat(4000) + "hidden" + "z".repeat(8000);
  const structuredContent = { output, exit_code: 7 };
  const bash = {
    ...base,
    toolName: "bash",
    isError: true,
    details: { fullOutputPath: "/tmp/log" },
    structuredContent,
    content: [
      {
        type: "text" as const,
        text: "tail\n\n[Showing lines 2-2001 of 2001. Full output: /tmp/log]\n\nCommand exited with code 7",
      },
    ],
  };
  const result = toolFeedback(bash);
  expect(result?.structuredContent).toBe(structuredContent);
  expect(result?.content).toEqual([
    {
      type: "text",
      text: `${"a".repeat(4000)}\n[... omitted ...]\n${"z".repeat(8000)}\n\n[Full output: /tmp/log]\n\nCommand exited with code 7`,
    },
  ]);
  expect(toolFeedback({ ...bash, structuredContent: undefined })).toBeUndefined();
  expect(toolFeedback({ ...bash, structuredContent: { output: 42 } })).toBeUndefined();
  expect(toolFeedback({ ...bash, details: { fullOutputPath: 42 } })).toBeUndefined();
  expect(toolFeedback({ ...bash, details: undefined })).toBeUndefined();
});

test("early Bash previews keep a private full log and preserve exit status", () => {
  const status = "\n\nCommand exited with code 2";
  function bash(output: string) {
    return {
      ...base,
      toolName: "bash",
      isError: true,
      details: undefined,
      content: [{ type: "text" as const, text: output + status }],
      structuredContent: { output, truncated: false, exit_code: 2 },
    };
  }
  expect(toolFeedback(bash("a".repeat(12000)))).toBeUndefined();
  expect(toolFeedback(bash("normal\r\nline\r\n"))).toBeUndefined();
  const long = bash("a".repeat(12001));
  expect(toolFeedback({ ...long, parentToolCallId: "script" })).toBeUndefined();
  expect(toolFeedback({ ...long, content: [{ type: "text", text: "redacted" }] })).toBeUndefined();
  for (const [output, preview] of [
    [
      "a".repeat(4000) + "X" + "b".repeat(8000),
      "a".repeat(4000) + "\n[... omitted ...]\n" + "b".repeat(8000),
    ],
    ["start\r\n0%\r50%\r100%\r\nend", "start\r\n100%\r\nend"],
  ]) {
    const event = bash(output);
    const result = toolFeedback(event);
    const { fullOutputPath: path } = Value.Parse(
      Type.Object({ fullOutputPath: Type.String() }),
      result?.details
    );
    try {
      expect(statSync(path).mode & 0o777).toBe(0o600);
      expect(readFileSync(path, "utf8")).toBe(output);
      expect(result?.structuredContent).toBe(event.structuredContent);
      expect(result?.content).toEqual([
        { type: "text", text: `${preview}\n\n[Full output: ${path}]${status}` },
      ]);
    } finally {
      unlinkSync(path);
    }
  }
});
