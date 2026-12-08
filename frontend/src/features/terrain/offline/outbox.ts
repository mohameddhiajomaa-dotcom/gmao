import { isIssue } from "./db";
import type { OperationKind, OutboxOp, Payload, PhotoPhase, PhotoRow, PhotoTarget } from "./db";
import type { TerrainDb } from "./db";

/**
 * UUID v4. `crypto.randomUUID` n'existe qu'en contexte sûr (HTTPS, `localhost`) : sur une adresse
 * http du réseau local, les octets aléatoires de `getRandomValues` le remplacent.
 */
export function newKey(): string {
  if (typeof crypto.randomUUID === "function") return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

/** Ajoute une saisie à la file, datée de l'heure du téléphone. */
export async function enqueue(
  db: TerrainDb,
  kind: OperationKind,
  entity: string,
  payload: Payload,
): Promise<OutboxOp> {
  const now = new Date().toISOString();
  const op: OutboxOp = {
    key: newKey(),
    kind,
    entity,
    at: now,
    payload,
    status: "pending",
    createdAt: now,
  };
  op.seq = await db.outbox.add(op);
  return op;
}

/** Saisies à envoyer, dans l'ordre de saisie. */
export async function pending(db: TerrainDb): Promise<OutboxOp[]> {
  return (await db.outbox.orderBy("seq").toArray()).filter((op) => op.status === "pending");
}

/** Conflits et refus à régler à l'écran Synchro. */
export async function issues(db: TerrainDb): Promise<OutboxOp[]> {
  return (await db.outbox.orderBy("seq").toArray()).filter(isIssue);
}

export type Resolution = "retry" | "force" | "partial" | "abandon" | { quantity: string };

/**
 * Règle une saisie en conflit ou refusée. Hors abandon, elle repart à sa place dans la file avec
 * une **nouvelle clé** (le serveur garde le résultat de l'ancienne).
 */
export async function resolve(db: TerrainDb, key: string, choice: Resolution): Promise<void> {
  await db.transaction("rw", db.outbox, db.photos, async () => {
    const op = await db.outbox.where("key").equals(key).first();
    if (!op || op.seq === undefined) return;
    if (choice === "abandon") {
      await db.outbox.delete(op.seq);
      if (op.kind === "request.create") {
        await db.photos.where("targetId").equals(op.entity).delete();
      }
      return;
    }
    const payload = { ...op.payload };
    if (choice === "force") payload.force = true;
    if (choice === "partial") payload.allow_partial = true;
    if (typeof choice === "object") payload.quantity = choice.quantity;
    await db.outbox.update(op.seq, {
      key: newKey(),
      payload,
      status: "pending",
      result: undefined,
    });
  });
}

/** Garde une photo prise sur le terrain ; elle part après les saisies de son OT ou de sa DI. */
export async function addPhoto(
  db: TerrainDb,
  {
    target,
    targetId,
    phase,
    file,
  }: { target: PhotoTarget; targetId: string; phase: PhotoPhase; file: File },
): Promise<PhotoRow> {
  const row: PhotoRow = {
    key: newKey(),
    target,
    targetId,
    phase,
    data: await file.arrayBuffer(),
    type: file.type || "image/jpeg",
    name: file.name || "photo.jpg",
    at: new Date().toISOString(),
    status: "pending",
  };
  await db.photos.add(row);
  return row;
}

/** Photo refusée : la renvoyer (nouvelle clé) ou l'abandonner. */
export async function resolvePhoto(
  db: TerrainDb,
  key: string,
  choice: "retry" | "abandon",
): Promise<void> {
  if (choice === "abandon") {
    await db.photos.delete(key);
    return;
  }
  const photo = await db.photos.get(key);
  if (!photo) return;
  await db.transaction("rw", db.photos, async () => {
    await db.photos.delete(key);
    await db.photos.add({ ...photo, key: newKey(), status: "pending", error: undefined });
  });
}

/** Saisies et photos pas encore passées sur le serveur (les appliquées ne comptent plus). */
export async function unsent(db: TerrainDb): Promise<number> {
  const ops = await db.outbox.filter((op) => op.status !== "applied").count();
  return ops + (await db.photos.count());
}
