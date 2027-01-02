import { expect, test } from "bun:test";

import { parseCli } from "./packages/hunk/src/app/cli";
import { resolveConfiguredCliInput } from "./packages/hunk/src/core/run/config";
import { resolveExtensionCommands } from "./packages/hunk/src/extensions/apply";
import { getBundledUIRegistry } from "./packages/hunk/src/extensions/default/ui";
import { loadStartupExtensions } from "./packages/hunk/src/extensions/startup";
import {
  builtinCommandKeyDefaults,
  builtinCommandMatchProbes,
} from "./packages/hunk/src/ui/lib/appCommands";
import {
  buildExtensionAppCommands,
  extensionCommandKeyDefaults,
} from "./packages/hunk/src/ui/lib/extensionCommands";
import { resolveCommandKeys } from "./packages/hunk/src/ui/lib/keymap";
import { createFileViewInput } from "./packages/hunk/src/ui/fileViews/host";
import { validateFileViewLayout } from "./packages/hunk/src/ui/fileViews/layout";
import { createTestDiffFile } from "./test/helpers/diff-helpers";

test("ribbons keep source anchors independent across an uneven replacement", async () => {
  const { loaded } = await loadReviewExtensions();
  const view = loaded.registry.fileViews.find((entry) => entry.extensionId === "ribbons")!.view;
  const file = createTestDiffFile({ before: "a\nb\nc\n", after: "a\nx\ny\nc\n", context: 3 });
  file.patch = "@@ -1,3 +1,4 @@\n a\n-b\n+x\n+y\n c\n";
  const input = createFileViewInput(file, 100, new AbortController().signal);
  const layout = await view.layout(input);
  expect(validateFileViewLayout(layout, 1, 100).valid).toBe(true);
  expect(layout!.rows[3]!.sourceRanges).toEqual([
    { side: "old", range: [3, 3] },
    { side: "new", range: [3, 3] },
  ]);
  expect(layout!.rows[3]!.spans[0]!.text).toContain("c");
  expect(layout!.rows[3]!.spans[1]!.text.trim()).not.toBe("");
  expect(layout!.rows[4]!.sourceRanges).toEqual([{ side: "new", range: [4, 4] }]);
  expect(await view.layout({ ...input, width: 71 })).toBeNull();
});

async function loadReviewExtensions() {
  const input = await parseCli([
    "bun",
    "hunk",
    "--extension",
    process.env.HUNK_TEST_EXTENSIONS!,
    "patch",
    "-",
    "--pager",
  ]);
  if (input.kind !== "patch") throw new Error("Expected a patch review");
  const configured = resolveConfiguredCliInput(input, { env: process.env });
  const loaded = await loadStartupExtensions({
    extensions: configured.extensions,
    cliExtensionPaths: configured.input.options.extensionPaths,
    env: process.env,
    projectRoot: configured.projectRoot,
  });
  return { loaded, configured };
}

test("deployed config loads every extension command without key collisions", async () => {
  const { loaded, configured } = await loadReviewExtensions();
  expect(loaded.issues).toEqual([]);
  expect(loaded.loaded.map(({ id }) => id)).toContain("hunk-commit-log");
  expect(loaded.loaded.map(({ id }) => id)).toContain("hunk-guide");
  expect(loaded.loaded.map(({ id }) => id)).toContain("hunk-lens");
  expect(loaded.loaded.map(({ id }) => id)).toContain("hunk-reviewed");
  expect(loaded.loaded.map(({ id }) => id)).toContain("jev-priority");
  expect(loaded.registry.changesetTransforms.map(({ extensionId }) => extensionId)).toContain(
    "jev-priority"
  );

  const registered = resolveExtensionCommands({
    commands: [...getBundledUIRegistry().commands, ...loaded.registry.commands],
  });
  expect(registered.issues).toEqual([]);

  const keymap = resolveCommandKeys({
    defaults: [...builtinCommandKeyDefaults(), ...extensionCommandKeyDefaults(registered.commands)],
    userBindings: configured.keybindings,
  });
  expect(keymap.issues).toEqual([]);

  const resolved = buildExtensionAppCommands({
    registered: registered.commands,
    builtins: builtinCommandMatchProbes(keymap.keys),
    resolvedKeys: keymap.keys,
    runCommand: () => {},
  });
  expect(resolved.conflicts).toEqual([]);

  expect(keymap.keys.get("hunk.review.nextNote")).toEqual([]);
  expect(keymap.keys.get("hunk.search.next")).toEqual(["n"]);
  expect(keymap.keys.get("hunk-commit-log.next")).toEqual(["ctrl+n"]);
  expect(keymap.keys.get("hunk-reviewed.toggle")).toEqual(["x"]);
  expect(keymap.keys.get("hunk-reviewed.toggleHunk")).toEqual(["H"]);
  expect(keymap.keys.get("ribbons.toggle")).toEqual(["alt+b"]);
});

test.each([
  [["--no-extensions"]],
  [["--disable-extension", "ribbons"]],
  [["--disable-extension", "jev-priority"]],
  [["--disable-extension", "hunk-commit-log"]],
  [["--disable-extension", "hunk-guide"]],
  [["--disable-extension", "hunk-lens"]],
  [["--disable-extension", "hunk-reviewed"]],
])("packaged extensions honor selection controls: %j", async (flags) => {
  const input = await parseCli([
    "bun",
    "hunk",
    "--extension",
    process.env.HUNK_TEST_EXTENSIONS!,
    "patch",
    "-",
    ...flags,
  ]);
  if (input.kind !== "patch") throw new Error("Expected a patch review");
  const configured = resolveConfiguredCliInput(input, { env: process.env });
  const loaded = await loadStartupExtensions({
    extensions: configured.extensions,
    cliExtensionPaths: configured.input.options.extensionPaths,
    cliSelectionOverrides: configured.input.options.extensionSelectionOverrides,
    env: process.env,
    projectRoot: configured.projectRoot,
  });
  expect(loaded.issues).toEqual([]);
  const ids = loaded.loaded.map(({ id }) => id);
  for (const id of [
    "hunk-commit-log",
    "hunk-guide",
    "hunk-lens",
    "hunk-reviewed",
    "jev-priority",
    "ribbons",
  ]) {
    expect(ids.includes(id)).toBe(flags[0] !== "--no-extensions" && flags[1] !== id);
  }
});
