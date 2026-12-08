import { cleanup } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { tokenStore } from "@/lib/auth/token-store";
import { technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { snapshotFixture, TECH } from "./fixtures";
import { deleteTerrainDb, openTerrainDb, type OutboxOp, type Snapshot } from "./offline/db";
import { lastUser } from "./offline/session";

export const terrainMe = { ...technicianFixture, id: TECH.id, full_name: TECH.full_name };

type SentOperation = { key: string; kind: string; payload: Record<string, unknown> };

/**
 * Ouvre l'application terrain sur `path` avec l'instantané de test déjà sur le téléphone. Le
 * serveur simulé met les saisies reçues de côté (`sent`) et répond « en attente » : elles restent
 * dans la file, que les tests lisent directement.
 */
export async function renderTerrain(
  path: string,
  { snapshot = snapshotFixture(), ops = [] }: { snapshot?: Snapshot; ops?: OutboxOp[] } = {},
) {
  const sent: SentOperation[] = [];
  tokenStore.set("token");
  lastUser.set(TECH);
  const db = openTerrainDb(TECH.id);
  await db.snapshot.put({ id: "current", data: snapshot, fetchedAt: new Date().toISOString() });
  if (ops.length) await db.outbox.bulkAdd(ops);
  server.use(
    http.get("*/api/v1/me/", () => HttpResponse.json(terrainMe)),
    http.get("*/api/v1/mobile/bootstrap/", () => HttpResponse.json(snapshot)),
    http.post("*/api/v1/mobile/sync/", async ({ request }) => {
      const { operations } = (await request.json()) as { operations: SentOperation[] };
      sent.push(...operations);
      return HttpResponse.json({
        results: operations.map((op) => ({
          key: op.key,
          status: "HELD",
          entity: null,
          code: "held",
          message: "",
          errors: {},
          detail: {},
          result: {},
        })),
      });
    }),
  );
  return { ...renderWithRouter(path), db, sent };
}

export async function queued(kind?: string) {
  const rows = await openTerrainDb(TECH.id).outbox.orderBy("seq").toArray();
  return kind ? rows.filter((op) => op.kind === kind) : rows;
}

/** Démonte l'application avant d'effacer sa base (sinon ses abonnements lisent une base fermée). */
export async function cleanupTerrain() {
  cleanup();
  lastUser.clear();
  await deleteTerrainDb(TECH.id);
}
