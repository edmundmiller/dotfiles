export function render(runs) {
  const recent = runs.filter((r) => r.at).slice(-7);
  const latest = recent.at(-1);
  const value = (n) => (Number.isFinite(n) ? Math.round(n) : "·");
  const date = (r) =>
    new Date(r.day).toLocaleDateString("en-US", {
      month: "short",
      day: "numeric",
      timeZone: "UTC",
    });
  const history = recent.filter((r) => r.scope === "daily" && r.access_shortcuts != null);
  const delta =
    history.length > 1 ? latest.access_shortcuts - history.at(-2).access_shortcuts : null;
  const title =
    latest.access_shortcuts == null
      ? "Access shortcuts: no complete scan"
      : `${value(latest.access_shortcuts)} access shortcuts flagged${delta == null || latest.scope !== "daily" ? "" : delta === 0 ? ", unchanged" : `, ${Math.abs(delta)} ${delta < 0 ? "fewer" : "more"}`}`;
  const rows = [
    ["Access shortcuts", "access_shortcuts"],
    ["Open", "open"],
    ["Unread", "unread"],
    ["Needs Edmund", "needs_me"],
    ["Oldest wait (h)", "oldest_hours"],
    ["Overrides", "overrides"],
  ];
  const shown = recent.slice(-3);
  return `<style>main{font:14px/1.45 system-ui;font-variant-numeric:tabular-nums}p{margin:4px 0}table{width:100%;border-collapse:collapse;margin:12px 0}td,th{padding:5px 0;text-align:right;border-bottom:1px solid color-mix(in srgb,currentColor 13%,transparent)}th:first-child{text-align:left}th{font-weight:400}tbody tr:first-child>*{color:var(--chart-1,#3884cb);font-weight:650}.ui-title{font-size:18px;font-weight:600}.ui-caption,.ui-sub,thead{opacity:.77;font-size:13px}</style>
  <main><div class="ui-header"><p class="ui-title">${title}</p>
  <p class="ui-sub">Target: zero. Jev counts each route once per thread.${latest.failed ? ` ${value(latest.failed)} scans failed.` : ""}</p></div>
  <table><thead><tr><th>Lower is better</th>${shown.map((r) => `<th>${date(r)}${r.scope === "partial" ? "*" : ""}</th>`).join("")}</tr></thead>
  <tbody>${rows.map(([label, key]) => `<tr><th>${label}</th>${shown.map((r) => `<td>${value(r[key])}</td>`).join("")}</tr>`).join("")}</tbody></table>
  ${
    latest.scope === "inventory"
      ? `<p>Dec 27 reviews, open before → after</p>${runs
          .filter((r) => r.remaining != null)
          .map(
            (r) =>
              `<p class="ui-sub">${r.scope === "puck" ? "Puck" : "Original group"} &nbsp; ${value(r.reviewed)} → ${value(r.remaining)}</p>`
          )
          .join("")}`
      : `<p>Archive ${value(latest.archive)} · Ship then archive ${value(latest.ship_then_archive)} · Reactivate ${value(latest.reactivate)}</p><p class="ui-sub">Templates: CI ${value(latest.ci)}, rebase ${value(latest.rebase)}, finished ${value(latest.finished)}, unfinished ${value(latest.unfinished)}</p>`
  }
  <p class="ui-caption">Amp inventory and Thread Archive Results · Chicago dates. A dot means unmeasured or inapplicable.${shown.some((r) => r.scope === "partial") ? " * Partial sweep." : ""}</p></main>`;
}
