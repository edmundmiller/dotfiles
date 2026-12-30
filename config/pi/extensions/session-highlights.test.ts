import { expect, test } from "bun:test";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import "./lib/mock-tui";

const { default: sessionHighlights } = await import("./session-highlights");

const quote = "Who gets the invite?";
const classifier = { provider: "openrouter", id: "openai/gpt-6-luna-decisions" };

test("direct discovery without a classifier leaves Pi alone", () => {
  // SAFETY: An unconfigured extension must not require any Pi APIs.
  expect(() => sessionHighlights({} as ExtensionAPI)).not.toThrow();
});

function session(
  action = "s1",
  reply = "listed",
  stopReason = "stop",
  scores: Record<string, number> = {}
) {
  type Event = { aborted?: boolean };
  const events = new Map<string, (event?: Event) => void>();
  let transform = (markdown: string, _ctx: { messageId?: string; isStreaming?: boolean }) =>
    markdown;
  type SessionState = {
    editor: string;
    widget?: string[];
    calls: number;
    warning: string;
    lookup: string[];
    candidates: string[];
  };
  const state: SessionState = {
    editor: "",
    calls: 0,
    warning: "",
    lookup: [],
    candidates: [],
  };
  const message = {
    role: "assistant",
    provider: "anthropic",
    stopReason: "stop",
    content: [{ type: "text", text: `Ready. ${quote}\n- Invite both\n- Only the first` }],
  };
  const ctx = {
    mode: "tui",
    sessionManager: { getBranch: () => [{ type: "message", message, id: "last" }] },
    modelRegistry: {
      findOfType: (...args: string[]) => {
        state.lookup = args;
        return classifier;
      },
      classify: async (
        _model: typeof classifier,
        input: { questions: { action: { criteria: Record<string, string> } } }
      ) => {
        state.candidates = Object.values(input.questions.action.criteria);
        state.calls++;
        return {
          stopReason,
          answers: {
            action: { type: "choice", choice: action },
            ...Object.fromEntries(
              Object.entries(scores).map(([id, probability]) => [id, { type: "bool", probability }])
            ),
            reply: { type: "choice", choice: reply },
          },
        };
      },
    },
    ui: {
      notify: (warning: string) => {
        state.warning = warning;
      },
      theme: { fg: (_: string, text: string) => text, bold: (text: string) => text },
      setWidget: (_: string, factory?: Function) => {
        const lines = factory?.({ invalidate() {} }, ctx.ui.theme)
          .render(80)
          .map((s: string) => s.trim())
          .filter(Boolean);
        state.widget = lines?.length ? lines : undefined;
      },
      getEditorText: () => state.editor,
      setEditorText: (text: string) => {
        state.editor = text;
      },
    },
  };
  sessionHighlights(
    // SAFETY: The fixture implements all three registration methods this extension calls.
    {
      registerMarkdownTransformer: (fn: typeof transform) => {
        transform = fn;
      },
      on: (name: string, handler: Function) =>
        events.set(name, (event = {}) => handler(event, ctx)),
      registerShortcut: (name: string, shortcut: { handler: Function }) =>
        events.set(name, () => shortcut.handler(ctx)),
    } as ExtensionAPI,
    classifier
  );
  const render = (id = "last", markdown = message.content[0].text) =>
    transform(markdown, { messageId: id });
  const live = (text = message.content[0].text, isStreaming = false) =>
    transform(text, { isStreaming });
  return {
    state,
    ctx,
    message,
    render,
    live,
    fire: (name: string, event?: Event) => events.get(name)!(event),
  };
}

test("settled live replies paint without a replay ID and clear on the next run", async () => {
  const { state, message, live, fire } = session("s1", "confirm", "stop", { s0: 0.98 });
  message.content[0].text = "**Photos are missing.** Retry?";
  const text = "**\x1b[36mPhotos are missing.\x1b[39m** Retry?";
  fire("agent_start");
  expect(state.calls).toBe(0);
  fire("agent_settled", { aborted: false });
  await Bun.sleep(0);
  expect(state.calls).toBe(1);
  expect(live(text)).toContain("\x1b[48;2;35;79;48mRetry?\x1b[49m");
  expect(live(text, true)).toBe(text);
  expect(live("Previously. Retry?")).toBe("Previously. Retry?");
  fire("alt+2");
  expect(state.editor).toBe("No");
  fire("agent_start");
  expect(live(text)).toBe(text);
  expect(state.widget).toBeUndefined();
});

test("aborts and unfinished tool turns never classify", () => {
  const { state, message, fire } = session();
  fire("agent_settled", { aborted: true });
  message.stopReason = "toolUse";
  fire("agent_settled");
  expect(state.calls).toBe(0);
});

test("resume paints the original decision once, only in the latest assistant message", async () => {
  const { state, fire, render, message } = session("s1", "listed", "stop", { s1: 1 });
  const original = message.content[0].text;
  fire("session_start");
  await Bun.sleep(0);
  expect(state.lookup).toEqual(["classifier", classifier.provider, classifier.id]);
  expect(state.calls).toBe(1);
  expect(render()).toBe(original.replace(quote, `\x1b[48;2;35;79;48m${quote}\x1b[49m`));
  expect(render("older")).toBe(original);
  expect(message.content[0].text).toBe(original);
  expect(state.widget).toEqual(["Alt+1  Invite both", "Alt+2  Only the first"]);
  fire("alt+2");
  fire("alt+1");
  expect(state.editor).toBe("Only the first");
  fire("agent_start");
  expect(state.widget).toBeUndefined();
  expect(render()).toBe(original);
});

test("a decision keeps its place beside the strongest distinct findings", async () => {
  const { state, render, message, fire } = session("s4", "confirm", "stop", {
    s0: 0.8,
    s1: 0.99,
    s2: 0.98,
    s3: 0.94,
  });
  message.content[0].text =
    "Restore is slower. Photos are missing. Photos are missing. Keys expired. Retry?";
  fire("session_start");
  await Bun.sleep(0);
  expect(render()).toBe(
    "Restore is slower. \x1b[48;2;35;79;48mPhotos are missing.\x1b[49m Photos are missing. \x1b[48;2;35;79;48mKeys expired.\x1b[49m \x1b[48;2;35;79;48mRetry?\x1b[49m"
  );
  expect(state.widget).toEqual(["Alt+1  Yes", "Alt+2  No"]);
  expect(state.calls).toBe(1);
});

test("a takeaway needs no reply and cannot activate a draft", async () => {
  const { state, render, message, fire } = session("none", "confirm", "stop", {
    s0: 0.95,
    s1: 0.2,
  });
  const finding = "**The backup excludes all uploaded photos.**";
  message.content[0].text = `${finding} I checked the manifest.`;
  fire("session_start");
  await Bun.sleep(0);
  expect(state.candidates).toContain(finding);
  expect(render()).toBe(`\x1b[48;2;35;79;48m${finding}\x1b[49m I checked the manifest.`);
  expect(state.widget).toBeUndefined();
  fire("alt+1");
  expect(state.editor).toBe("");
  expect(state.calls).toBe(1);
});

test("wrapped bold text keeps its existing emphasis inside the highlight", async () => {
  const { message, fire, render } = session("s0", "none");
  message.content[0].text = "Should I **keep both** backups?";
  const decorated = "Should I **\x1b[36mkeep both\x1b[39m** backups?";
  fire("session_start");
  await Bun.sleep(0);
  expect(render("last", decorated)).toBe(`\x1b[48;2;35;79;48m${decorated}\x1b[49m`);
});

test("a question above a long report remains selectable", async () => {
  const { state, fire, message } = session();
  message.content[0].text += Array.from({ length: 500 }, (_, i) => `\nCheck ${i} passed.`).join("");
  fire("session_start");
  expect(state.candidates).toContain("Ready.");
  expect(state.candidates).toContain(quote);
  expect(state.candidates).toContain("Check 499 passed.");
});

test("a late result cannot revive a previous branch's question", async () => {
  const { state, fire, message, ctx } = session();
  fire("session_start");
  message.role = "user";
  fire("session_tree");
  await Bun.sleep(0);
  expect(state.widget).toBeUndefined();
  message.role = "assistant";
  ctx.mode = "rpc";
  fire("session_start");
  expect(state.calls).toBe(1);
});

test("reject invented quotes and unsafe editor commands", async () => {
  for (const action of ["none", "Deploy?", "s1"]) {
    const { state, fire, message } = session(action);
    message.content[0].text = `Ready. ${quote}\n- !run\n- /quit`;
    fire("session_start");
    await Bun.sleep(0);
    expect(state.widget).toBeUndefined();
  }
});

test("classifier errors ignore answers and report the configured provider without fallback", async () => {
  const { state, fire } = session("s1", "confirm", "error");
  fire("session_start");
  await Bun.sleep(0);
  expect(state.widget).toBeUndefined();
  expect(state.warning).toContain(classifier.id);
  expect(state.calls).toBe(1);
});
