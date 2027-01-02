// Visual model: Corey Kaylor's DiffBandit (Apache-2.0), https://github.com/CoreyKaylor/diffbandit
// Original Hunk implementation. Paint only terminal cells so scrolling never leaves images behind.
import type {
  ExtensionFactory,
  ExtensionFileViewInput,
  ExtensionFileViewLayout,
  ExtensionFileViewRow,
  ExtensionFileViewSourceRange,
  ExtensionFileViewSpan,
} from "hunkdiff/extension";

const gutter = 12;
// Bits, in order: upper left, lower left, upper right, lower right.
const quadrants = " ▘▖▌▝▀▞▛▗▚▄▙▐▜▟█";

// Interpolate the two edges independently. An empty side tapers to the gap between lines.
function connect(grid: Uint8Array[], left: number, right: number, removed: number, added: number) {
  let previousTop = left * 2;
  let previousBottom = (left + removed) * 2;
  for (let x = 0; x < gutter * 2; x++) {
    const t = x / (gutter * 2 - 1);
    const weight = t * t * (3 - 2 * t);
    const top = Math.round(2 * (left + (right - left) * weight));
    const bottom = Math.round(2 * (left + removed + (right + added - left - removed) * weight));
    // Bridge steep offsets that cross several rows in one half-column.
    const start = Math.min(grid.length * 2 - 1, top, previousBottom);
    for (let y = start; y < Math.max(start + 1, bottom, previousTop); y++) {
      grid[y >> 1]![x >> 1]! |= 1 << ((x % 2) * 2 + (y % 2));
    }
    previousTop = top;
    previousBottom = bottom;
  }
}

const graphemes = new Intl.Segmenter(undefined, { granularity: "grapheme" });

function fit(text: string, width: number) {
  const size = Bun.stringWidth(text);
  if (size <= width) return text + " ".repeat(width - size);
  let prefix = "";
  let remaining = width - 1;
  for (const { segment } of graphemes.segment(text)) {
    const cells = Bun.stringWidth(segment);
    if (cells > remaining) break;
    prefix += segment;
    remaining -= cells;
  }
  return prefix + " ".repeat(remaining) + "…";
}

export function ribbons({
  file,
  width,
}: Pick<ExtensionFileViewInput, "file" | "width">): ExtensionFileViewLayout | null {
  if (width < 72 || !file.hunks?.length || file.patch.length > 1_000_000) return null;
  const lines = file.patch.split(/\r?\n/);
  let cursor = lines.findIndex((line) => line.startsWith("@@ "));
  const rows: ExtensionFileViewRow[] = [];
  const hunkRows: { startRow: number; endRow: number }[] = [];
  const pane = Math.floor((width - gutter - 2) / 2);
  for (const hunk of file.hunks) {
    const header = lines[cursor++];
    const match = header?.match(/^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@/);
    if (!match || !header) return null;
    const [, oldStart, oldCount = "1", newStart, newCount = "1"] = match;
    const height = Math.max(Number(oldCount), Number(newCount));
    if (!height || rows.length + height >= 10_000 || (rows.length + height + 1) * width > 900_000)
      return null;
    if (Number(oldStart) !== hunk.oldRange?.[0] || Number(newStart) !== hunk.newRange?.[0])
      return null;
    const digits = String(Math.max(Number(oldStart), Number(newStart)) + height - 1).length;
    const grid = Array.from({ length: height }, () => new Uint8Array(gutter));
    const old: ExtensionFileViewSpan[] = [];
    const next: ExtensionFileViewSpan[] = [];
    while (cursor < lines.length && !lines[cursor]!.startsWith("@@ ")) {
      const line = lines[cursor]!;
      if (!line && cursor === lines.length - 1) {
        cursor++;
        break;
      }
      if (line[0] === " ") {
        old.push({ text: line.slice(1) });
        next.push({ text: line.slice(1) });
        cursor++;
        continue;
      }
      const left = old.length;
      const right = next.length;
      while (lines[cursor]?.startsWith("-"))
        old.push({ text: lines[cursor++]!.slice(1), tone: "removed" });
      while (lines[cursor]?.startsWith("+"))
        next.push({ text: lines[cursor++]!.slice(1), tone: "added" });
      if (
        (old.length === left && next.length === right) ||
        old.length > height ||
        next.length > height
      )
        return null;
      connect(grid, left, right, old.length - left, next.length - right);
    }
    if (old.length !== Number(oldCount) || next.length !== Number(newCount)) return null;
    const startRow = rows.length;
    rows.push({
      id: `header-${hunk.index}`,
      spans: [{ text: fit(match[0], width), tone: "muted" }],
    });
    for (const [i, cells] of grid.entries()) {
      const sourceRanges: ExtensionFileViewSourceRange[] = [];
      function column(
        side: "old" | "new",
        span: ExtensionFileViewSpan | undefined,
        line: number
      ): ExtensionFileViewSpan {
        if (!span) return { text: " ".repeat(pane) };
        sourceRanges.push({ side, range: [line, line] });
        const sign = span.tone ? (side === "old" ? "−" : "+") : " ";
        return {
          text:
            `${String(line).padStart(digits)} ${sign} ` +
            fit(span.text.replaceAll("\t", "  "), pane - digits - 3),
          tone: span.tone,
        };
      }
      const band = Array.from(cells, (bits) => quadrants[bits]).join("");
      rows.push({
        id: `line-${hunk.index}-${i}`,
        spans: [
          column("old", old[i], Number(oldStart) + i),
          { text: ` ${band} `, tone: "accent" },
          column("new", next[i], Number(newStart) + i),
        ],
        sourceRanges,
      });
    }
    hunkRows.push({ startRow, endRow: rows.length - 1 });
  }
  return cursor === lines.length ? { rows, hunkRows } : null;
}

const register: ExtensionFactory = (hunk) => {
  hunk.registerFileView({
    id: "ribbons",
    title: "Diff ribbons",
    matches: (file) => !file.isBinary && !file.isTooLarge && !!file.hunks?.length,
    layout: ribbons,
  });
  hunk.registerCommand({ id: "toggle", title: "Toggle diff ribbons", key: "alt+b" }, (ctx) => {
    ctx.fileViews.toggle("ribbons");
  });
};

export default register;
