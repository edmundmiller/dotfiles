import {
  constants,
  createCipheriv,
  createPublicKey,
  publicEncrypt,
  randomBytes,
} from "node:crypto";
import { readFileSync } from "node:fs";

// Only the ephemeral public key is a workflow input. No decryption key is persisted.
const recipient = createPublicKey({
  key: Buffer.from(process.env.RECOVERY_RECIPIENT, "base64"),
  format: "der",
  type: "spki",
});
if (recipient.asymmetricKeyType !== "rsa" || recipient.asymmetricKeyDetails.modulusLength < 3072)
  throw new Error("Recovery needs an RSA recipient of at least 3072 bits");
const run = process.env.GITHUB_RUN_ID;
const sha = process.env.GITHUB_SHA;
const key = randomBytes(32);
const iv = randomBytes(12);
const cipher = createCipheriv("aes-256-gcm", key, iv);
cipher.setAAD(Buffer.from(`${run}:${sha}`));
const payload = Buffer.concat([cipher.update(readFileSync(0)), cipher.final()]);
console.log(
  JSON.stringify({
    run,
    sha,
    key: publicEncrypt(
      { key: recipient, padding: constants.RSA_PKCS1_OAEP_PADDING, oaepHash: "sha256" },
      key
    ).toString("base64"),
    iv: iv.toString("base64"),
    tag: cipher.getAuthTag().toString("base64"),
    payload: payload.toString("base64"),
  })
);
