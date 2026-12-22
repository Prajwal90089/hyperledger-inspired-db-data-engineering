// Security keys. Private keys are created here, stored encrypted with a passphrase, and never sent to the server.
import { api } from "./api";

type Stored = { version: 1; userId: string; salt: string; iv: string; data: string; publicKey: string };
type Unlocked = { userId: string; decrypt: CryptoKey; sign: CryptoKey };
let unlocked: Unlocked | null = null;

const b64 = (b: ArrayBuffer | Uint8Array) => {
  let s = "";
  for (const x of b instanceof Uint8Array ? b : new Uint8Array(b)) s += String.fromCharCode(x);
  return btoa(s);
};
const bytes = (s: string) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
const slot = (userId: string) => "enhancex-keys-" + userId;
const RSA = { name: "RSA-OAEP", hash: "SHA-256" };
const EC = { name: "ECDSA", namedCurve: "P-256" };

async function locker(passphrase: string, salt: Uint8Array<ArrayBuffer>) {
  const base = await crypto.subtle.importKey("raw", new TextEncoder().encode(passphrase), "PBKDF2", false, ["deriveKey"]);
  return crypto.subtle.deriveKey({ name: "PBKDF2", salt, iterations: 600_000, hash: "SHA-256" }, base, { name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
}

export async function createKeys(userId: string, passphrase: string, password: string) {
  const [enc, sig] = await Promise.all([
    crypto.subtle.generateKey({ ...RSA, modulusLength: 3072, publicExponent: new Uint8Array([1, 0, 1]) }, true, ["encrypt", "decrypt"]),
    crypto.subtle.generateKey(EC, true, ["sign", "verify"]),
  ]);
  const publicKey = b64(await crypto.subtle.exportKey("spki", enc.publicKey));
  const secret = JSON.stringify({ enc: b64(await crypto.subtle.exportKey("pkcs8", enc.privateKey)), sig: b64(await crypto.subtle.exportKey("pkcs8", sig.privateKey)) });
  const salt = crypto.getRandomValues(new Uint8Array(16)), iv = crypto.getRandomValues(new Uint8Array(12));
  const data = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, await locker(passphrase, salt), new TextEncoder().encode(secret));
  await api("/users/me/public-key", { method: "PUT", body: { encryption_public_key: publicKey, signing_public_key: b64(await crypto.subtle.exportKey("spki", sig.publicKey)), password } });
  localStorage.setItem(slot(userId), JSON.stringify({ version: 1, userId, salt: b64(salt), iv: b64(iv), data: b64(data), publicKey } satisfies Stored));
  await openKeys(userId, passphrase);
}

export async function openKeys(userId: string, passphrase: string) {
  const raw = localStorage.getItem(slot(userId));
  if (!raw) throw new Error("Your security keys are not on this device. Load your backup file first");
  const s: Stored = JSON.parse(raw);
  let secret: { enc: string; sig: string };
  try {
    const plain = await crypto.subtle.decrypt({ name: "AES-GCM", iv: bytes(s.iv) }, await locker(passphrase, bytes(s.salt)), bytes(s.data));
    secret = JSON.parse(new TextDecoder().decode(plain));
  } catch {
    throw new Error("That passphrase is wrong");
  }
  unlocked = {
    userId,
    decrypt: await crypto.subtle.importKey("pkcs8", bytes(secret.enc), RSA, false, ["decrypt"]),
    sign: await crypto.subtle.importKey("pkcs8", bytes(secret.sig), EC, false, ["sign"]),
  };
}

export const forgetKeys = () => { unlocked = null; };
export const keysOpen = (userId: string) => unlocked?.userId === userId;
export const keysHere = (userId: string, publicKey: string | null) => {
  const raw = localStorage.getItem(slot(userId));
  return !!raw && JSON.parse(raw).publicKey === publicKey;
};
export const backupText = (userId: string) => localStorage.getItem(slot(userId));
export function restoreKeys(userId: string, publicKey: string | null, text: string) {
  let s: Stored;
  try { s = JSON.parse(text); } catch { throw new Error("That is not a backup file"); }
  if (s.version !== 1 || s.userId !== userId || s.publicKey !== publicKey) throw new Error("This backup does not belong to your current keys");
  localStorage.setItem(slot(userId), text);
}

export async function openKeyFile(text: string, datasetId: string): Promise<string> {
  let f: any;
  try { f = JSON.parse(text); } catch { throw new Error("That is not a key file"); }
  if (f.version !== 1 || !f.wrappedKey) throw new Error("That is not a key file");
  if (f.blockId !== datasetId) throw new Error(`This key file is for another dataset (${f.fileName})`);
  if (f.recipientId !== unlocked!.userId) throw new Error("This key file was made for someone else");
  try {
    return b64(await crypto.subtle.decrypt(RSA, unlocked!.decrypt, bytes(f.wrappedKey)));
  } catch {
    throw new Error("Your security keys cannot open this file. If you replaced your keys, ask for a new key file");
  }
}

export async function sign(statement: string) {
  return b64(await crypto.subtle.sign({ name: "ECDSA", hash: "SHA-256" }, unlocked!.sign, new TextEncoder().encode(statement)));
}

export function saveFile(name: string, content: BlobPart, type = "application/json") {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([content], { type }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 10_000);
}
