import { expect, mock, test } from "bun:test";

// Pi supplies pi-tui at runtime; this checkout has no node_modules. Plain-text
// stand-ins are exact for the unstyled strings these tests render.
mock.module("@earendil-works/pi-tui", () => ({
  visibleWidth: (text: string) => [...text].length,
  truncateToWidth: (text: string, width: number, ellipsis = "...") =>
    [...text].length <= width
      ? text
      : [...text].slice(0, width - [...ellipsis].length).join("") + ellipsis,
}));
const { fitSegments, formatTokens, locationSegments, sessionSegments, statusLine } =
  await import("./compact-footer");

const plain = { fg: (_tone: string, text: string) => text };

const stats = {
  model: "claude-opus-5-5",
  thinking: "medium",
  contextPercent: 4.9,
  contextWindow: 1_000_000,
  cost: 0.339,
  subscription: true,
  input: 18,
  output: 1700,
};

test("wide footer shows model, context, cost and tokens", () => {
  expect(fitSegments(sessionSegments(stats), 120, plain)).toBe(
    "opus-5-5 medium · ctx 5%/1.0M · $0.34 sub · ↑18 ↓1.7k"
  );
});

test("narrow footer drops low-priority segments whole instead of cutting the model", () => {
  expect(fitSegments(sessionSegments(stats), 40, plain)).toBe("opus-5-5 medium · ctx 5%/1.0M");
  expect(fitSegments(sessionSegments(stats), 10, plain)).toBe("opus-5-5 …");
});

test("unknown context and free models stay readable", () => {
  const line = fitSegments(
    sessionSegments({
      ...stats,
      contextPercent: null,
      cost: 0,
      subscription: false,
      input: 0,
      output: 0,
      thinking: "off",
    }),
    80,
    plain
  );
  expect(line).toBe("opus-5-5 · ctx ?/1.0M");
});

test("location hides a detached jj HEAD but keeps real branches and session names", () => {
  const seg = (branch: string | null) =>
    fitSegments(
      locationSegments("/Users/e/.config/dotfiles", "/Users/e", "footer fix", branch),
      80,
      plain
    );
  expect(seg("detached")).toBe("~/.config/dotfiles · footer fix");
  expect(seg("main")).toBe("~/.config/dotfiles · footer fix · main");
  expect(fitSegments(locationSegments("/Users/eve/x", "/Users/e"), 80, plain)).toBe("/Users/eve/x");
});

test("statuses are sorted, single-line and separated", () => {
  const statuses = new Map([
    ["z", "hoard"],
    ["a", "yolo\nmode"],
    ["m", ""],
  ]);
  expect(statusLine(statuses, 80, plain)).toBe("yolo mode · hoard");
  expect(statusLine(new Map(), 80, plain)).toBeUndefined();
});

test("routine yolo and hoarder statuses are hidden, hoarder errors are kept", () => {
  const dim = (text: string) => `\x1b[2m${text}\x1b[22m`;
  const quiet = new Map([
    ["pi-permission-system", "yolo"],
    ["session-hoarder", dim("↑1 hoard")],
    ["sub-pace", "Pace under budget"],
  ]);
  expect(statusLine(quiet, 80, plain)).toBe("Pace under budget");
  for (const text of ["◇hoard", "○hoard off", "⠋hoard"]) {
    expect(statusLine(new Map([["session-hoarder", dim(text)]]), 80, plain)).toBeUndefined();
  }
  expect(statusLine(new Map([["session-hoarder", dim("!hoard")]]), 80, plain)).toBe(dim("!hoard"));
  expect(statusLine(new Map([["other", "yolo"]]), 80, plain)).toBe("yolo");
});

test("token formatting", () => {
  expect([
    formatTokens(999),
    formatTokens(1700),
    formatTokens(49_000),
    formatTokens(304_000),
    formatTokens(1_000_000),
  ]).toEqual(["999", "1.7k", "49k", "304k", "1.0M"]);
});
