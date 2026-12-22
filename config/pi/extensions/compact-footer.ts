/**
 * compact-footer - a width-aware replacement for Pi's built-in footer.
 *
 * Line 1: model · thinking · context used · cost, then token counts if they fit.
 * Line 2: cwd · session name · git branch (omitted when HEAD is detached, as in jj repos).
 * Line 3: extension statuses separated by " · ", minus routine yolo/hoarder noise.
 *
 * Segments are added in priority order and dropped from the end when the
 * terminal is narrow, so the model and context gauge survive a split pane.
 * `/footer` toggles back to the built-in footer for the current session.
 */

import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { truncateToWidth, visibleWidth } from "@earendil-works/pi-tui";

type Tone = "dim" | "muted" | "accent" | "warning" | "error";
export type Segment = { text: string; tone?: Tone };
type Theme = { fg(tone: string, text: string): string };

export type FooterStats = {
  model?: string;
  thinking?: string;
  contextPercent?: number | null;
  contextWindow?: number;
  cost: number;
  subscription: boolean;
  input: number;
  output: number;
};

const SEPARATOR = " · ";

export function formatTokens(n: number): string {
  if (n < 1000) return `${n}`;
  if (n < 1_000_000) return `${(n / 1000).toFixed(n < 10_000 ? 1 : 0)}k`;
  return `${(n / 1_000_000).toFixed(n < 10_000_000 ? 1 : 0)}M`;
}

export function shortenModel(id: string): string {
  return id.replace(/^claude-/, "");
}

export function contextTone(percent: number | null | undefined): Tone {
  if (percent == null) return "muted";
  if (percent > 90) return "error";
  if (percent > 70) return "warning";
  return "muted";
}

/** Session segments, highest priority first. */
export function sessionSegments(stats: FooterStats): Segment[] {
  const segments: Segment[] = [];
  const model = stats.model ? shortenModel(stats.model) : "no model";
  const thinking = stats.thinking && stats.thinking !== "off" ? ` ${stats.thinking}` : "";
  segments.push({ text: `${model}${thinking}`, tone: "accent" });

  const window = stats.contextWindow ? `/${formatTokens(stats.contextWindow)}` : "";
  const percent = stats.contextPercent == null ? "?" : `${Math.round(stats.contextPercent)}%`;
  segments.push({ text: `ctx ${percent}${window}`, tone: contextTone(stats.contextPercent) });

  if (stats.cost > 0 || stats.subscription) {
    segments.push({
      text: `$${stats.cost.toFixed(2)}${stats.subscription ? " sub" : ""}`,
      tone: "muted",
    });
  }
  if (stats.input || stats.output) {
    segments.push({
      text: `↑${formatTokens(stats.input)} ↓${formatTokens(stats.output)}`,
      tone: "dim",
    });
  }
  return segments;
}

export function locationSegments(
  cwd: string,
  home: string | undefined,
  sessionName?: string,
  branch?: string | null
): Segment[] {
  const path =
    home && (cwd === home || cwd.startsWith(`${home}/`)) ? `~${cwd.slice(home.length)}` : cwd;
  const segments: Segment[] = [{ text: path, tone: "dim" }];
  if (sessionName) segments.push({ text: sessionName, tone: "muted" });
  if (branch && branch !== "detached") segments.push({ text: branch, tone: "dim" });
  return segments;
}

/** Keep the first segment (truncated if needed) and as many later segments as fit whole. */
export function fitSegments(segments: Segment[], width: number, theme: Theme): string {
  if (segments.length === 0 || width <= 0) return "";
  const sep = theme.fg("dim", SEPARATOR);
  const [first, ...rest] = segments;
  let line = theme.fg(first.tone ?? "dim", first.text);
  let used = visibleWidth(first.text);
  for (const segment of rest) {
    const cost = SEPARATOR.length + visibleWidth(segment.text);
    if (used + cost > width) break;
    line += sep + theme.fg(segment.tone ?? "dim", segment.text);
    used += cost;
  }
  return truncateToWidth(line, width, theme.fg("dim", "…"));
}

// eslint-disable-next-line no-control-regex -- strips SGR colour codes before matching.
const ANSI = /\x1b\[[0-9;]*m/g;

/**
 * Hide statuses that only restate the normal configuration. YOLO is the
 * Nix-managed default for pi-permission-system, and Session Hoarder's routine
 * states (ready, pending, syncing, off) are noise; its `!hoard` error stays.
 */
export function isQuietStatus(key: string, text: string): boolean {
  const plain = text.replace(ANSI, "").trim();
  if (key === "pi-permission-system") return plain === "yolo";
  if (key === "session-hoarder") return !plain.startsWith("!");
  return false;
}

export function statusLine(
  statuses: Iterable<[string, string]>,
  width: number,
  theme: Theme
): string | undefined {
  const texts = [...statuses]
    .filter(([key, text]) => !isQuietStatus(key, text))
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([, text]) => text.replace(/[\r\n\t]+/g, " ").trim())
    .filter((text) => visibleWidth(text) > 0);
  if (texts.length === 0) return undefined;
  return truncateToWidth(texts.join(theme.fg("dim", SEPARATOR)), width, theme.fg("dim", "…"));
}

type Usage = { input: number; output: number; cost: { total: number } };

type UsageTotals = { input: number; output: number; cost: number };

function usageTotals(ctx: ExtensionContext): UsageTotals {
  const totals: UsageTotals = { input: 0, output: 0, cost: 0 };
  const add = (usage: Usage | undefined) => {
    if (!usage) return;
    totals.input += usage.input ?? 0;
    totals.output += usage.output ?? 0;
    totals.cost += usage.cost?.total ?? 0;
  };
  // Same accounting as Pi's built-in footer: assistant turns, tool-reported
  // usage, explicit usage entries and summary generation.
  for (const entry of ctx.sessionManager.getEntries()) {
    if (entry.type === "usage") add(entry.usage);
    else if (entry.type === "message") {
      const message = entry.message;
      if (message.role === "assistant" || message.role === "toolResult") add(message.usage);
    } else if (entry.type === "branch_summary" || entry.type === "compaction") add(entry.usage);
  }
  return totals;
}

export default function compactFooter(pi: ExtensionAPI) {
  let enabled = true;
  let requestRender: (() => void) | undefined;

  const install = (ctx: ExtensionContext) => {
    if (!ctx.hasUI) return;
    if (!enabled) {
      ctx.ui.setFooter(undefined);
      requestRender = undefined;
      return;
    }
    let cache: { key: string; totals: UsageTotals } | undefined;
    ctx.ui.setFooter((tui, theme, footerData) => {
      requestRender = () => tui.requestRender();
      const unsubscribe = footerData.onBranchChange(() => tui.requestRender());
      return {
        dispose() {
          unsubscribe();
          requestRender = undefined;
        },
        invalidate() {},
        render(width: number): string[] {
          const sm = ctx.sessionManager;
          const key = `${sm.getSessionId()}:${sm.getLeafId()}:${sm.getEntries().length}`;
          if (cache?.key !== key) cache = { key, totals: usageTotals(ctx) };
          const usage = ctx.getContextUsage();
          const model = ctx.model;
          const stats: FooterStats = {
            model: model?.id,
            thinking: model?.reasoning ? pi.getThinkingLevel() : undefined,
            contextPercent: usage?.percent,
            contextWindow: usage?.contextWindow ?? model?.contextWindow,
            cost: cache.totals.cost,
            subscription: model ? ctx.modelRegistry.isUsingOAuth(model) : false,
            input: cache.totals.input,
            output: cache.totals.output,
          };
          const lines = [
            fitSegments(sessionSegments(stats), width, theme),
            fitSegments(
              locationSegments(
                sm.getCwd(),
                process.env.HOME,
                sm.getSessionName(),
                footerData.getGitBranch()
              ),
              width,
              theme
            ),
          ];
          const statuses = statusLine(footerData.getExtensionStatuses(), width, theme);
          if (statuses) lines.push(statuses);
          return lines;
        },
      };
    });
  };

  pi.on("session_start", (_event, ctx) => install(ctx));
  pi.on("model_select", () => requestRender?.());
  pi.on("thinking_level_select", () => requestRender?.());

  pi.registerCommand("footer", {
    description: "Toggle between the compact footer and Pi's built-in footer",
    handler: async (_args, ctx) => {
      enabled = !enabled;
      install(ctx);
      ctx.ui.notify(enabled ? "Compact footer enabled" : "Built-in footer restored", "info");
    },
  });
}
