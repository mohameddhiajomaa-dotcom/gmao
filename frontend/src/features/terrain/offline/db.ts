import Dexie, { type EntityTable } from "dexie";
import type { components } from "@/lib/api/schema";

/** Données du terrain gardées sur le téléphone (lot 26.2, E81) : une base par utilisateur. */
export type Snapshot = components["schemas"]["MobileBootstrap"];
export type SnapshotWorkOrder = components["schemas"]["MobileWorkOrder"];
export type SyncResult = components["schemas"]["MobileSyncResult"];
export type OperationKind = components["schemas"]["MobileOperationKindEnum"];
export type Payload = Record<string, unknown>;

/** `applied` : passée sur le serveur, gardée pour l'affichage jusqu'au prochain instantané. */
export type OutboxStatus = "pending" | "applied" | "conflict" | "rejected";

export function isIssue(op: { status: OutboxStatus }): boolean {
  return op.status === "conflict" || op.status === "rejected";
}

/** Une saisie en attente d'envoi (ou en conflit, ou refusée), dans l'ordre de saisie (`seq`). */
export type OutboxOp = {
  seq?: number;
  key: string;
  kind: OperationKind;
  /** OT (ou DI) de la saisie : les saisies d'un même objet partent dans l'ordre. */
  entity: string;
  /** Heure de saisie sur le téléphone (ISO). */
  at: string;
  payload: Payload;
  status: OutboxStatus;
  result?: SyncResult;
  createdAt: string;
};

export type PhotoTarget = "work_order" | "work_request";
export type PhotoPhase = "BEFORE" | "AFTER" | null;

export type PhotoRow = {
  key: string;
  target: PhotoTarget;
  targetId: string;
  phase: PhotoPhase;
  /** Octets de l'image (un `Blob` ne se garde pas partout de la même façon). */
  data: ArrayBuffer;
  type: string;
  name: string;
  at: string;
  status: "pending" | "rejected";
  error?: string;
};

export type SnapshotRow = {
  id: "current";
  data: Snapshot;
  fetchedAt: string;
  /** OT gardés de l'instantané précédent : sortis de la liste mais avec des saisies en file. */
  orphans?: string[];
};
export type MetaRow = { id: string; value: unknown };

export class TerrainDb extends Dexie {
  snapshot!: EntityTable<SnapshotRow, "id">;
  outbox!: EntityTable<OutboxOp, "seq">;
  photos!: EntityTable<PhotoRow, "key">;
  meta!: EntityTable<MetaRow, "id">;

  constructor(name: string) {
    super(name);
    this.version(1).stores({
      snapshot: "&id",
      outbox: "++seq, &key, entity, status",
      photos: "&key, targetId, status",
      meta: "&id",
    });
  }
}

const opened = new Map<string, TerrainDb>();

export function terrainDbName(userId: string): string {
  return `gmao-terrain-${userId}`;
}

export function openTerrainDb(userId: string): TerrainDb {
  let db = opened.get(userId);
  if (!db) {
    db = new TerrainDb(terrainDbName(userId));
    opened.set(userId, db);
  }
  return db;
}

export async function deleteTerrainDb(userId: string): Promise<void> {
  const db = opened.get(userId);
  opened.delete(userId);
  if (db) {
    db.close();
  }
  await Dexie.delete(terrainDbName(userId));
}

export async function readMeta<T>(db: TerrainDb, id: string): Promise<T | undefined> {
  return (await db.meta.get(id))?.value as T | undefined;
}

export async function writeMeta(db: TerrainDb, id: string, value: unknown): Promise<void> {
  await db.meta.put({ id, value });
}
