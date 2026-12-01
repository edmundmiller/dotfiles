import { DurableObject } from "cloudflare:workers";
import { JOBS, transition } from "./policy.mjs";

export class BackupWatchdog extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.sql = ctx.storage.sql;
    this.sql.exec(
      "CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY CHECK(id=1), value TEXT NOT NULL)"
    );
    this.sql.exec(
      "CREATE TABLE IF NOT EXISTS outbox (id INTEGER PRIMARY KEY AUTOINCREMENT, subject TEXT NOT NULL, body TEXT NOT NULL)"
    );
    this.sql.exec(
      "CREATE TABLE IF NOT EXISTS deliveries (id INTEGER PRIMARY KEY, subject TEXT NOT NULL, message_id TEXT NOT NULL, sent_at INTEGER NOT NULL)"
    );
  }

  read() {
    const rows = this.sql.exec("SELECT value FROM state WHERE id=1").toArray();
    return rows.length ? JSON.parse(rows[0].value) : null;
  }

  async record(job, event) {
    const now = Date.now();
    this.ctx.storage.transactionSync(() => {
      const { state, notification } = transition(this.read(), job, event, now);
      this.sql.exec("INSERT OR REPLACE INTO state VALUES (1, ?)", JSON.stringify(state));
      if (notification) {
        const subject = `[UNAS backup] ${notification}: ${job}`;
        const body = `${subject}\n\nTime: ${new Date(now).toISOString()}\nEvent: ${event}\nLast successful job: ${state.lastSuccess === null ? "not yet reported" : new Date(state.lastSuccess).toISOString()}\n\nThis monitors the UNAS NAS. Check systemd job logs on 192.168.1.206.\nNo backup data is included in this message.`;
        this.sql.exec("INSERT INTO outbox(subject, body) VALUES (?, ?)", subject, body);
      }
    });
    await this.schedule();
    return this.status();
  }

  async schedule() {
    const pending = this.sql.exec("SELECT id FROM outbox LIMIT 1").toArray().length > 0;
    const deadline = this.read()?.deadline;
    if (pending) await this.ctx.storage.setAlarm(Date.now() + 1000);
    else if (deadline !== null && deadline !== undefined) await this.ctx.storage.setAlarm(deadline);
    else await this.ctx.storage.deleteAlarm();
  }

  status() {
    return {
      state: this.read(),
      pending: this.sql.exec("SELECT COUNT(*) AS count FROM outbox").one().count,
      deliveries: this.sql.exec("SELECT * FROM deliveries ORDER BY id DESC LIMIT 8").toArray(),
    };
  }

  async alarm() {
    const state = this.read();
    if (state) await this.record(state.job, "timeout");
    // Keep a retry scheduled even if the provider is unavailable for longer than
    // Cloudflare's bounded automatic alarm retries.
    await this.ctx.storage.setAlarm(Date.now() + 60_000);
    const message = this.sql.exec("SELECT * FROM outbox ORDER BY id LIMIT 1").toArray()[0];
    if (message) {
      const result = await this.env.EMAIL.send({
        from: this.env.FROM_EMAIL,
        to: this.env.TO_EMAIL,
        subject: message.subject,
        text: message.body,
      });
      this.ctx.storage.transactionSync(() => {
        this.sql.exec(
          "INSERT INTO deliveries VALUES (?, ?, ?, ?)",
          message.id,
          message.subject,
          result.messageId,
          Date.now()
        );
        this.sql.exec("DELETE FROM outbox WHERE id=?", message.id);
        this.sql.exec(
          "DELETE FROM deliveries WHERE id NOT IN (SELECT id FROM deliveries ORDER BY id DESC LIMIT 16)"
        );
      });
      console.log(
        JSON.stringify({
          event: "backup_email_accepted",
          subject: message.subject,
          messageId: result.messageId,
        })
      );
    }
    await this.schedule();
  }
}

export default {
  async fetch(request, env) {
    const token = request.headers.get("Authorization") ?? "";
    const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(token));
    const hex = Array.from(new Uint8Array(digest), (byte) =>
      byte.toString(16).padStart(2, "0")
    ).join("");
    if (hex !== env.TOKEN_SHA256) return new Response("Unauthorized", { status: 401 });
    const pathname = new URL(request.url).pathname;
    if (request.method === "GET" && pathname === "/status") {
      const statuses = await Promise.all(
        Object.keys(JOBS).map(async (job) => [job, await env.WATCHDOG.getByName(job).status()])
      );
      return Response.json(Object.fromEntries(statuses));
    }
    const match = /^\/jobs\/(snapshots|replication|restic)\/(arm|start|success|fail)$/.exec(
      pathname
    );
    if (request.method !== "POST" || !match) return new Response("Not found", { status: 404 });
    return Response.json(await env.WATCHDOG.getByName(match[1]).record(match[1], match[2]));
  },
};
