import { execFileSync } from "node:child_process";
import { closeSync, openSync, readFileSync, renameSync, unlinkSync, writeFileSync } from "node:fs";
import { randomUUID } from "node:crypto";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createRequire } from "node:module";

const { SpeakerEmbeddingExtractor, Vad } = createRequire(import.meta.url)("sherpa-onnx-node");
const phrases = ["yo rex", "dictate", "send", "next", "open head"];
const takeOrder = [...phrases.flatMap((phrase) => [phrase, phrase]), "passage", ...phrases];
const sampleRate = 16000;

// Hex needs seekable audio. Unlink the private file before writing any samples.
function transcribe(samples) {
  const path = join(tmpdir(), `rex-${randomUUID()}.wav`);
  const writer = openSync(path, "wx", 0o600);
  const reader = openSync(path, "r");
  try {
    unlinkSync(path);
    // Hex can reject tightly cropped single syllables as silence.
    const leading = sampleRate / 4;
    const bytes = (samples.length + leading + sampleRate / 2) * 2;
    const wav = Buffer.alloc(44 + bytes);
    wav.write("RIFF");
    wav.writeUInt32LE(bytes + 36, 4);
    wav.write("WAVEfmt ", 8);
    wav.writeUInt32LE(16, 16);
    wav.writeUInt16LE(1, 20);
    wav.writeUInt16LE(1, 22);
    wav.writeUInt32LE(sampleRate, 24);
    wav.writeUInt32LE(sampleRate * 2, 28);
    wav.writeUInt16LE(2, 32);
    wav.writeUInt16LE(16, 34);
    wav.write("data", 36);
    wav.writeUInt32LE(bytes, 40);
    samples.forEach((x, index) =>
      wav.writeInt16LE(Math.max(-1, Math.min(1, x)) * 32767, 44 + (leading + index) * 2)
    );
    writeFileSync(writer, wav);
    return execFileSync("hex", ["transcribe", "/dev/fd/3"], {
      stdio: ["ignore", "pipe", "ignore", reader],
      encoding: "utf8",
      timeout: 15000,
    }).trim();
  } finally {
    closeSync(reader);
    closeSync(writer);
  }
}

function similarity(a, b) {
  return a.reduce((sum, value, i) => sum + value * b[i], 0);
}

function matchesPhrase(profile, phrase, vector) {
  const scores = profile[phrase].map((sample) => similarity(sample, vector));
  return Math.max(...scores) >= 0.6 && Math.min(...scores) >= 0.4;
}

/** Use a separate phrase bank for each physical input. Never accept an unchecked take. */
export class Speaker {
  constructor(models) {
    this.extractor = new SpeakerEmbeddingExtractor({
      model: join(models, "speaker.onnx"),
      numThreads: 1,
    });
    this.vad = new Vad(
      {
        sampleRate,
        numThreads: 1,
        sileroVad: {
          model: join(models, "silero.onnx"),
          threshold: 0.4,
          windowSize: 512,
          minSpeechDuration: 0.12,
          minSilenceDuration: 0.55,
          maxSpeechDuration: 20,
        },
      },
      30
    );
  }
  vector(samples) {
    const stream = this.extractor.createStream();
    stream.acceptWaveform({ samples, sampleRate });
    stream.inputFinished();
    if (!this.extractor.isReady(stream)) throw Error("Too short");
    const values = this.extractor.compute(stream, false);
    const norm = Math.hypot(...values);
    if (!Number.isFinite(norm) || norm === 0) throw Error("Invalid embedding");
    return Array.from(values, (value) => value / norm);
  }
  recognize(samples, profile, session) {
    const vector = this.vector(samples);
    if (
      !session.draft &&
      Date.now() >= session.awakeUntil &&
      !matchesPhrase(profile, "yo rex", vector)
    )
      return;
    const voice = similarity(vector, profile.passage);
    if (!(voice >= 0.32)) return;
    const text = transcribe(samples);
    const command = normalize(text);
    if (phrases.includes(command) && !matchesPhrase(profile, command, vector)) return;
    if (!phrases.includes(command) && !(voice >= 0.45)) return;
    if (!text) return;
    return { text, command };
  }
}

function normalize(text) {
  return text
    .toLowerCase()
    .replace(/[.,!?]/g, "")
    .trim();
}

/** The final five attempts validate the saved exemplars without training on them. */
export class Enrollment {
  profile = {};
  step = 0;
  constructor(path, reference) {
    this.path = path;
    this.reference = reference && JSON.parse(readFileSync(reference, "utf8")).passage;
  }
  accept(samples, speaker) {
    const phrase = takeOrder[this.step];
    const check = this.step > 10;
    if (phrase === "passage" && samples.length < sampleRate * 3)
      return "Read the whole passage without a long pause.";
    const vector = speaker.vector(samples);
    if (phrase === "passage") {
      if (this.reference && !(similarity(vector, this.reference) >= 0.48))
        return "Voice differs from your first microphone. Try again.";
      if (!phrases.every((key) => this.profile[key].every((v) => similarity(v, vector) >= 0.32)))
        return "Your takes sound different. Try again or restart setup.";
      this.profile.passage = vector;
    } else {
      if (normalize(transcribe(samples)) !== phrase) return "Say only the phrase shown. Try again.";
      const takes = (this.profile[phrase] ??= []);
      if (check) {
        if (
          !matchesPhrase(this.profile, phrase, vector) ||
          similarity(vector, this.profile.passage) < 0.32
        )
          return "Voice check missed. Say it again.";
      } else {
        if (takes.length && similarity(takes[0], vector) < 0.5)
          return "That sounded different. Try again.";
        takes.push(vector);
      }
    }
    if (this.step + 1 === takeOrder.length) {
      const tmp = `${this.path}.${randomUUID()}`;
      writeFileSync(tmp, JSON.stringify(this.profile), { mode: 0o600, flag: "wx" });
      renameSync(tmp, this.path);
    }
    this.step++;
    return "";
  }
}
