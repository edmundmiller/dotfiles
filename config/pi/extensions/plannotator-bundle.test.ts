import { describe, expect, test } from "bun:test";
import { mkdtempSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

import { buildPlannotatorBundle } from "./lazy-plannotator";

const plannotatorHostGlobal: typeof globalThis & { __dotfilesPiLazyPluginHost?: unknown } =
  globalThis;

describe("Plannotator release bundling", () => {
  for (const keyImport of ["", 'import { Key } from "@earendil-works/pi-tui";']) {
    test(`loads an entrypoint ${keyImport ? "with" : "without"} the old Key import`, async () => {
      const root = mkdtempSync(join(tmpdir(), "plannotator-bundle-"));
      const previousHost = plannotatorHostGlobal.__dotfilesPiLazyPluginHost;
      const host = { Type: Symbol("Pi host Type"), Key: Symbol("Pi host Key") };
      plannotatorHostGlobal.__dotfilesPiLazyPluginHost = host;
      try {
        writeFileSync(
          join(root, "index.ts"),
          `import { Type } from "@earendil-works/pi-ai";
${keyImport}
export default () => ({ schema: Type, status: "Plannotator ready" });
`
        );
        const output = join(root, "bundle.js");
        buildPlannotatorBundle(root, output);
        const module = await import(pathToFileURL(output).href);
        expect(module.default().schema).toBe(host.Type);
        expect(module.default().status).toBe("Plannotator ready");
        expect(readdirSync(root).sort()).toEqual(["bundle.js", "index.ts"]);
      } finally {
        if (previousHost === undefined) delete plannotatorHostGlobal.__dotfilesPiLazyPluginHost;
        else plannotatorHostGlobal.__dotfilesPiLazyPluginHost = previousHost;
        rmSync(root, { recursive: true, force: true });
      }
    });
  }

  test("rejects an unsupported host import before writing a bundle", () => {
    const root = mkdtempSync(join(tmpdir(), "plannotator-bundle-"));
    try {
      writeFileSync(join(root, "index.ts"), 'export default () => "not compatible";');
      expect(() => buildPlannotatorBundle(root, join(root, "bundle.js"))).toThrow(
        "Plannotator entrypoint imports changed"
      );
      expect(readdirSync(root)).toEqual(["index.ts"]);
    } finally {
      rmSync(root, { recursive: true, force: true });
    }
  });
});
