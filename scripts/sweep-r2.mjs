import { S3Client } from "bun";

const bucket = new S3Client({
  endpoint: "https://57398029d3d0add95bdad89deaa41864.r2.cloudflarestorage.com",
  bucket: "thread-sweep-metrics",
  region: "auto",
  accessKeyId: process.env.SWEEP_R2_ACCESS_KEY_ID,
  secretAccessKey: process.env.SWEEP_R2_SECRET_ACCESS_KEY,
});
const lines = (await Bun.file(process.argv[2]).text()).trim().split("\n");
const existing = new Set((await bucket.list({ prefix: "v1/" })).contents?.map((o) => o.key));
for (const line of lines) {
  const { run } = JSON.parse(line);
  if (!/^(T-[a-f0-9-]{36}|legacy-2026-12-27-(review|puck))$/.test(run)) throw Error("Invalid run");
  const key = `v1/${run}.jsonl`;
  if (existing.has(key) && line !== lines.at(-1)) continue;
  const file = bucket.file(key);
  if (!existing.has(key)) await file.write(line + "\n", { type: "application/x-ndjson" });
  if ((await file.text()) !== line + "\n") throw Error("R2 readback mismatch");
}
