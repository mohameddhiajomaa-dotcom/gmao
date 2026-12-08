import { api } from "@/lib/api/client";
import { isIssue, readMeta, writeMeta, type OutboxOp, type Snapshot, type TerrainDb } from "./db";
import { isNetworkError } from "./session";

const BATCH = 50;

export type SyncReport = {
  sent: number;
  applied: number;
  issues: number;
  held: number;
  photos: number;
  refreshed: boolean;
  auth: "ok" | "expired";
  offline: boolean;
  failed: boolean;
};

type LooseRequest = (
  path: string,
  init: Record<string, unknown>,
) => Promise<{ data?: unknown; error?: unknown; response: Response }>;
const loosePost = api.POST as unknown as LooseRequest;

class Stop extends Error {
  constructor(readonly reason: "offline" | "expired" | "failed") {
    super(reason);
  }
}

function stopFor(response: Response): never {
  throw new Stop(response.status === 401 ? "expired" : "failed");
}

async function call<T>(request: () => Promise<{ data?: T; response: Response }>) {
  try {
    const result = await request();
    if (!result.response.ok && result.response.status !== 400) stopFor(result.response);
    return result;
  } catch (error) {
    if (error instanceof Stop) throw error;
    if (isNetworkError(error)) throw new Stop("offline");
    throw error;
  }
}

/** 1. Saisies en file, par lots, dans l'ordre ; celles d'un OT bloqué restent en file. */
async function sendOperations(db: TerrainDb, report: SyncReport): Promise<void> {
  const all = await db.outbox.orderBy("seq").toArray();
  const blocked = new Set(all.filter(isIssue).map((op) => op.entity));
  const queue = all.filter((op) => op.status === "pending");
  while (queue.length) {
    const chunk: OutboxOp[] = [];
    while (queue.length && chunk.length < BATCH) {
      const op = queue.shift()!;
      if (blocked.has(op.entity)) report.held += 1;
      else chunk.push(op);
    }
    if (!chunk.length) break;
    const { data, response } = await call(() =>
      api.POST("/api/v1/mobile/sync/", {
        body: {
          operations: chunk.map((op) => ({
            key: op.key,
            kind: op.kind,
            at: op.at,
            payload: op.payload,
          })),
        },
      }),
    );
    if (!data) stopFor(response);
    report.sent += chunk.length;
    const byKey = new Map(chunk.map((op) => [op.key, op]));
    await db.transaction("rw", db.outbox, async () => {
      for (const result of data.results) {
        const op = byKey.get(result.key);
        if (!op || op.seq === undefined) continue;
        if (result.status === "APPLIED") {
          // Gardée (marquée) pour l'affichage jusqu'au nouvel instantané : sinon l'écran
          // reviendrait à l'état d'avant le temps de le recharger, ou jusqu'au réseau suivant.
          report.applied += 1;
          await db.outbox.update(op.seq, { status: "applied", result });
        } else if (result.status === "HELD") {
          report.held += 1;
          blocked.add(op.entity);
        } else {
          report.issues += 1;
          blocked.add(op.entity);
          await db.outbox.update(op.seq, {
            status: result.status === "CONFLICT" ? "conflict" : "rejected",
            result,
          });
        }
      }
    });
  }
}

/** 2. Photos, une à une, quand leur OT ou leur DI n'a plus de saisie en file. */
async function sendPhotos(db: TerrainDb, report: SyncReport): Promise<void> {
  const waiting = new Set(
    (await db.outbox.toArray()).filter((op) => op.status !== "applied").map((op) => op.entity),
  );
  const photos = (await db.photos.toArray()).filter(
    (photo) => photo.status === "pending" && !waiting.has(photo.targetId),
  );
  for (const photo of photos) {
    const fields: Record<string, string | Blob> = {
      key: photo.key,
      target: photo.target,
      target_id: photo.targetId,
      at: photo.at,
      file: new File([photo.data], photo.name, { type: photo.type }),
    };
    if (photo.phase) fields.phase = photo.phase;
    const { data, response } = await call(() =>
      loosePost("/api/v1/mobile/photos/", {
        body: fields,
        bodySerializer: (body: Record<string, string | Blob>) => {
          const form = new FormData();
          for (const [key, value] of Object.entries(body)) form.append(key, value);
          return form;
        },
      }),
    );
    if (response.ok) {
      report.photos += 1;
      await db.photos.delete(photo.key);
    } else {
      const message = (data as { message?: string } | undefined)?.message;
      await db.photos.update(photo.key, { status: "rejected", error: message ?? "" });
    }
  }
}

/** 3. Instantané à jour ; les OT sortis de la liste mais encore en file sont gardés. */
async function refresh(db: TerrainDb, report: SyncReport): Promise<void> {
  const { data, response } = await call(() => api.GET("/api/v1/mobile/bootstrap/"));
  if (!data) stopFor(response);
  const previous = await db.snapshot.get("current");
  const entities = new Set(
    (await db.outbox.toArray()).filter((op) => op.status !== "applied").map((op) => op.entity),
  );
  const present = new Set(data.work_orders.map((wo) => wo.id));
  const kept = (previous?.data.work_orders ?? []).filter(
    (wo) => !present.has(wo.id) && entities.has(wo.id),
  );
  const snapshot: Snapshot = { ...data, work_orders: [...data.work_orders, ...kept] };
  const now = new Date().toISOString();
  await db.transaction("rw", db.snapshot, db.outbox, async () => {
    await db.snapshot.put({
      id: "current",
      data: snapshot,
      fetchedAt: now,
      orphans: kept.map((wo) => wo.id),
    });
    // L'instantané contient maintenant leurs effets.
    await db.outbox.where("status").equals("applied").delete();
  });
  await writeMeta(db, "lastSync", now);
  report.refreshed = true;
}

async function run(db: TerrainDb): Promise<SyncReport> {
  const report: SyncReport = {
    sent: 0,
    applied: 0,
    issues: 0,
    held: 0,
    photos: 0,
    refreshed: false,
    auth: "ok",
    offline: false,
    failed: false,
  };
  try {
    await sendOperations(db, report);
    await sendPhotos(db, report);
    await refresh(db, report);
  } catch (error) {
    if (!(error instanceof Stop)) throw error;
    if (error.reason === "offline") report.offline = true;
    else if (error.reason === "expired") report.auth = "expired";
    else report.failed = true;
  }
  return report;
}

const running = new WeakMap<TerrainDb, Promise<SyncReport>>();

/**
 * Un passage de synchronisation (lot 26.2, E81) : saisies, puis photos, puis instantané. Un
 * seul passage à la fois par base : un second appel attend le premier et rend son rapport.
 */
export function syncOnce(db: TerrainDb): Promise<SyncReport> {
  const current = running.get(db);
  if (current) return current;
  const task = run(db).finally(() => running.delete(db));
  running.set(db, task);
  return task;
}

export async function lastSyncOf(db: TerrainDb): Promise<string | undefined> {
  return readMeta<string>(db, "lastSync");
}
