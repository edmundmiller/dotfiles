import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";

// Use Pi's loadout hook rather than disabling tools, which would also remove
// them from searchTools(). The benchmark-only hook is itself never advertised.
export default function (pi: ExtensionAPI) {
  pi.registerTool({
    name: "bench_loadout",
    label: "Benchmark loadout",
    description: "Benchmark loadout",
    exposure: "model-only",
    parameters: Type.Object({}),
    prepareLoadout({ callable }) {
      const names = callable
        .map((tool) => tool.name)
        .filter((name) =>
          /^(thimble_|memory_|scratchpad$|.*_github$|list_repositories$|commit_search$|.*goal)/.test(
            name
          )
        );
      return { hiddenDeclarations: ["bench_loadout", ...names] };
    },
    async execute() {
      throw new Error("Loadout hooks cannot be invoked");
    },
  });
}
