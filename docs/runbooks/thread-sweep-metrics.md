# Thread sweep metrics

The [chart](https://ampcode.com/artifacts/visuals/thread-sweep-metrics-8592d285-1a0c-4fb0-ae97-202d15c10044) and [JSONL ledger](https://ampcode.com/artifacts/sweep-ledger-b533f020-35e9-47c3-bbdc-c4eda8621865) belong to the owner only. One small batch a day needs neither a streaming pipeline nor Iceberg maintenance. A fresh dotfiles orb can export the ledger with `plugins.sweep_metrics({mode:"export"})` in code_exec after `npm ci --ignore-scripts --include=dev`. From the repo root run `uvx duckdb-cli`:

```sql
CREATE VIEW sweep AS SELECT * FROM read_ndjson_auto('.amp/in/orb-backup/sweep.jsonl', sample_size=-1);
SELECT day, scope, access_shortcuts, open, unread, needs_me, oldest_hours, overrides
FROM sweep ORDER BY day DESC;
SELECT day, t.* FROM sweep, unnest(threads) AS targets(t) ORDER BY day DESC;
```

Compare `scope='daily'` across similar scan windows and volumes. Partial runs are lower bounds. Inventory snapshots measure only open and unread. December 27 records the final Chicago review state, including separate Puck totals without individual archive IDs. Legacy `archived` is a verified outcome, not a decision. Missing numbers are unknown, never zero.

- Drive `access_shortcuts` toward zero with scan coverage steady or increasing. Count each Jev-flagged thread and route once per window, not each message. Flags warrant review. A missing or failed scan leaves the headline null; `observed_flags` retains partial findings.
- Reduce open and unread backlog, unresolved `needs_me` threads, oldest wait in hours and new overrides. Inventory includes all owned unarchived threads after triage. Wait starts at the first unanswered question. Count a corrected case once in the run that discovers it. Silence is not confirmation.
- Raise the share of eligible work resolved through archive or ship then archive. Reduce avoidable reactivations, asks and repeat prompts per template (`ci`, `rebase`, `finished`, `unfinished`). These are decisions, not receipts or quotas. Template counts overlap actions. Never optimize them by ignoring a blocker.

After the sweep saves its decision rows and monitor output, `daily` or `partial` writes one immutable record per run thread, reads it back and refreshes the chart. Retry the same run on a revision conflict. `sync` refreshes without adding a run. The mirror activates when both dotfiles project secrets `SWEEP_R2_ACCESS_KEY_ID` and `SWEEP_R2_SECRET_ACCESS_KEY` are available. Scope Object Read & Write to the private `thread-sweep-metrics` bucket only. The next write or sync copies missing history to `s3://thread-sweep-metrics/v1/*.jsonl` and checks new objects by reading them back. With DuckDB's R2 secret configured, use `r2://thread-sweep-metrics/v1/*.jsonl` and `union_by_name=true` in the view instead of the local path.
