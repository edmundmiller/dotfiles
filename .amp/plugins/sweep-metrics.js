export const description =
  "Record the daily sweep after logging its decisions, or export the private ledger for DuckDB.";

export default function (amp) {
  amp.registerTool({
    name: "sweep_metrics",
    description,
    inputSchema: {
      type: "object",
      required: ["mode"],
      properties: {
        mode: { type: "string", enum: ["export", "inventory", "daily", "partial", "sync"] },
        reviewed: {
          type: "integer",
          minimum: 0,
          description: "Required for daily and partial: distinct decision targets logged this run.",
        },
      },
    },
    async execute({ mode, reviewed }, ctx) {
      const { record } = await import("../../scripts/sweep-metrics.mjs");
      return record(ctx, mode, reviewed);
    },
  });
}
