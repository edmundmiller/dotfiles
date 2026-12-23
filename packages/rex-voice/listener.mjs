import { readFileSync } from "node:fs";
import { createInterface } from "node:readline";
import { VoiceSession } from "./commands.mjs";
import { Enrollment, Speaker } from "./speaker.mjs";

const [, , models, mode, path, reference] = process.argv;
const speaker = new Speaker(models);
const session = new VoiceSession();
const setup = mode === "enroll" ? new Enrollment(path, reference) : null;
const profile = setup ? null : JSON.parse(readFileSync(path, "utf8"));

function report(message = "") {
  console.log(JSON.stringify({ step: setup?.step ?? -1, message }));
}

async function processClip(samples, front) {
  if (setup) {
    report("Checking…");
    report(setup.accept(samples, speaker));
    return;
  }
  const phrase = speaker.recognize(samples, profile, session);
  if (phrase) await session.hear({ ...phrase, front });
  else if (session.draft) await session.cancel();
}

async function listen() {
  let pending = Buffer.alloc(0);
  const recent = [];
  report();
  for await (const line of createInterface({ input: process.stdin })) {
    if (line === "cancel") {
      await session.cancel();
      pending = Buffer.alloc(0);
      recent.length = 0;
      speaker.vad.reset();
      continue;
    }
    pending = Buffer.concat([pending, Buffer.from(line.slice(1), "base64")]);
    while (pending.length >= 2048) {
      const frame = new Float32Array(pending.buffer, pending.byteOffset, 512);
      recent.push(frame);
      if (recent.length > 680) recent.shift();
      speaker.vad.acceptWaveform(frame);
      pending = pending.subarray(2048);
      while (!speaker.vad.isEmpty()) {
        const { samples } = speaker.vad.front(false);
        speaker.vad.pop();
        try {
          // Preserve quiet consonants that fall just outside Silero's boundaries.
          const frames = recent.slice(-Math.ceil(samples.length / 512) - 25);
          const clip = new Float32Array(frames.length * 512);
          frames.forEach((part, index) => clip.set(part, index * 512));
          await processClip(clip, line[0] === "1");
          if (setup?.step === 16) return;
        } catch {
          await session.cancel();
          report("Couldn’t verify speech. Check Hex and try again.");
        }
      }
    }
  }
  await session.cancel();
}
await listen();
