import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";

const deferred = new Set([
  "read_github",
  "list_directory_github",
  "search_github",
  "glob_github",
  "list_repositories",
  "commit_search",
  "thimble_coverage",
  "thimble_card",
  "thimble_cite",
  "thimble_label",
  "memory_write",
  "scratchpad",
  "memory_read",
  "memory_forget",
  "memory_restore",
  "memory_search",
  "memory_status",
  "get_goal",
  "create_goal",
  "update_goal",
  "set_goal_tasks",
  "update_goal_task",
  "goal_questionnaire",
  "propose_goal_draft",
]);

// Pi attaches loadout hooks to active tools. Hide the hook itself and keep
// tools active so codemode can still discover and execute them.
const hook = "selective_discovery";

export default function (pi: ExtensionAPI) {
  pi.registerTool({
    name: hook,
    label: "Selective discovery",
    description: "Selective discovery",
    exposure: "model-only",
    parameters: Type.Object({}),
    prepareLoadout({ declared, callable }) {
      const codemode = declared.find((tool) => tool.name === "codemode");
      const names = callable.map((tool) => tool.name).filter((name) => deferred.has(name));
      if (!codemode || !names.length) return { hiddenDeclarations: [hook] };

      // Pi's codemode section omits direct tools hidden by another hook.
      return {
        hiddenDeclarations: [hook, ...names],
        descriptions: {
          codemode: `${codemode.description}\nAlso available via api() and tools: ${names.join(", ")}.`,
        },
      };
    },
    async execute() {
      throw new Error("Loadout hooks cannot be invoked");
    },
  });
}
