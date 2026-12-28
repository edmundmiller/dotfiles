import { review, snapshot } from "../../hosts/shared/disk-health/review.mjs";

export const description =
  "Triage the fleet with Jev using hey disks evidence and up to seven days of SMART history. Read-only. Report host issues separately from disk advisories.";

export default function (amp) {
  amp.registerTool({
    name: "review_disks",
    description,
    inputSchema: { type: "object", properties: {}, additionalProperties: false },
    async execute() {
      return review(snapshot(["--since", "7d"]), (request) =>
        amp.ai.decide({ model: "typesafe/jev", ...request })
      );
    },
  });
}
