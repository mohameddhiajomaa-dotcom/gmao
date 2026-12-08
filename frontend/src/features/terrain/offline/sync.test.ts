import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { server } from "@/test/server";
import { snapshotFixture, TASK_CHECK, TECH, WO_A, WO_B } from "../fixtures";
import { deleteTerrainDb, openTerrainDb, readMeta, type TerrainDb } from "./db";
import { buildView } from "./overlay";
import { addPhoto, enqueue } from "./outbox";
import { syncOnce } from "./sync";

type SentOperation = { key: string; kind: string; payload: Record<string, unknown> };
const WO_C = "0193a1b2-0000-7000-8000-00000000d0c9";
const REQUEST = "0193a1b2-0000-7000-8000-00000000e0e1";

function answer(statusOf: (op: SentOperation) => string, sent: SentOperation[][] = []) {
  return http.post("*/api/v1/mobile/sync/", async ({ request }) => {
    const { operations } = (await request.json()) as { operations: SentOperation[] };
    sent.push(operations);
    return HttpResponse.json({
      results: operations.map((op) => ({
        key: op.key,
        status: statusOf(op),
        entity: null,
        code: statusOf(op) === "CONFLICT" ? "changed" : "",
        message: statusOf(op) === "APPLIED" ? "" : "Refus",
        errors: {},
        detail: {},
        result: {},
      })),
    });
  });
}

const bootstrap = () =>
  http.get("*/api/v1/mobile/bootstrap/", () => HttpResponse.json(snapshotFixture()));

describe("Moteur de synchronisation (lot 26.2)", () => {
  let db: TerrainDb;

  beforeEach(() => {
    tokenStore.set("token");
    db = openTerrainDb(TECH.id);
  });
  afterEach(async () => {
    await deleteTerrainDb(TECH.id);
  });

  it("envoie les saisies dans l'ordre et ne garde que celles qui ne sont pas passées", async () => {
    const sent: SentOperation[][] = [];
    const byKind: Record<string, string> = {
      "work_order.start": "APPLIED",
      "task.result": "CONFLICT",
      "timer.start": "REJECTED",
      "timer.stop": "HELD",
    };
    server.use(
      answer((op) => byKind[op.kind], sent),
      bootstrap(),
    );
    await enqueue(db, "work_order.start", WO_A, { work_order: WO_A });
    await enqueue(db, "task.result", WO_A, { work_order: WO_A });
    await enqueue(db, "timer.start", WO_B, { work_order: WO_B });
    await enqueue(db, "timer.stop", WO_C, { work_order: WO_C });

    const report = await syncOnce(db);

    expect(sent[0].map((op) => op.kind)).toEqual([
      "work_order.start",
      "task.result",
      "timer.start",
      "timer.stop",
    ]);
    expect(report).toMatchObject({ sent: 4, applied: 1, issues: 2, held: 1, auth: "ok" });
    const rows = await db.outbox.orderBy("seq").toArray();
    expect(rows.map((row) => [row.kind, row.status])).toEqual([
      ["task.result", "conflict"],
      ["timer.start", "rejected"],
      ["timer.stop", "pending"],
    ]);
    expect(rows[0].result?.code).toBe("changed");
  });

  it("une saisie appliquée reste à l'écran jusqu'au nouvel instantané", async () => {
    await db.snapshot.put({ id: "current", data: snapshotFixture(), fetchedAt: "" });
    server.use(
      answer(() => "APPLIED"),
      http.get("*/api/v1/mobile/bootstrap/", () => HttpResponse.error()),
    );
    await enqueue(db, "work_order.start", WO_A, { work_order: WO_A });
    await enqueue(db, "task.result", WO_A, { work_order: WO_A, task: TASK_CHECK, result: "OK" });

    const report = await syncOnce(db);

    expect([report.applied, report.offline]).toEqual([2, true]);
    const view = buildView(
      await db.snapshot.get("current"),
      await db.outbox.orderBy("seq").toArray(),
      [],
    );
    const wo = view!.workOrders.find((row) => row.id === WO_A)!;
    expect(wo.base_state).toBe("IN_PROGRESS");
    expect(wo.tasks.find((task) => task.id === TASK_CHECK)!.result).toBe("OK");
    expect(wo.pendingCount).toBe(0);

    server.use(bootstrap());
    await syncOnce(db);
    expect(await db.outbox.count()).toBe(0);
  });

  it("n'envoie pas les saisies d'un OT qui a déjà un conflit à régler", async () => {
    const sent: SentOperation[][] = [];
    server.use(
      answer(() => "APPLIED", sent),
      bootstrap(),
    );
    const blocked = await enqueue(db, "task.result", WO_A, { work_order: WO_A });
    await db.outbox.update(blocked.seq!, { status: "conflict" });
    await enqueue(db, "timer.start", WO_A, { work_order: WO_A });
    await enqueue(db, "timer.start", WO_B, { work_order: WO_B });

    const report = await syncOnce(db);

    expect(sent[0].map((op) => op.payload.work_order)).toEqual([WO_B]);
    expect(report.held).toBe(1);
    expect(await db.outbox.count()).toBe(2);
  });

  it("envoie les photos après les saisies, et attend la DI encore en file", async () => {
    // Corps multipart lu en texte : l'analyse `formData()` de Node 24 refuse les `File` de jsdom.
    const forms: string[] = [];
    server.use(
      answer((op) => (op.kind === "request.create" ? "HELD" : "APPLIED")),
      bootstrap(),
      http.post("*/api/v1/mobile/photos/", async ({ request }) => {
        forms.push(await request.text());
        return HttpResponse.json(
          { key: "k", status: "APPLIED", code: "", message: "", errors: {}, document: "d" },
          { status: 201 },
        );
      }),
    );
    await enqueue(db, "request.create", REQUEST, { id: REQUEST, title: "Fuite" });
    const image = new File([new Uint8Array([1, 2])], "avant.jpg", { type: "image/jpeg" });
    await addPhoto(db, { target: "work_request", targetId: REQUEST, phase: null, file: image });
    const before = await addPhoto(db, {
      target: "work_order",
      targetId: WO_A,
      phase: "BEFORE",
      file: image,
    });

    const report = await syncOnce(db);

    expect(report.photos).toBe(1);
    expect(forms).toHaveLength(1);
    const field = (name: string) =>
      new RegExp(`name="${name}"\\r\\n\\r\\n([^\\r]*)\\r\\n`).exec(forms[0])?.[1];
    expect(field("key")).toBe(before.key);
    expect(field("target")).toBe("work_order");
    expect(field("target_id")).toBe(WO_A);
    expect(field("phase")).toBe("BEFORE");
    expect(forms[0]).toContain('name="file"');
    expect((await db.photos.toArray()).map((row) => row.targetId)).toEqual([REQUEST]);
  });

  it("garde l'instantané et l'heure de la dernière synchro", async () => {
    server.use(bootstrap());
    const report = await syncOnce(db);
    expect(report.refreshed).toBe(true);
    const row = await db.snapshot.get("current");
    expect(row?.data.work_orders).toHaveLength(3);
    expect(await readMeta<string>(db, "lastSync")).toBeTruthy();
  });

  it("garde les OT retirés de la liste tant qu'ils ont des saisies en attente", async () => {
    server.use(
      answer(() => "HELD"),
      bootstrap(),
    );
    await syncOnce(db);
    const smaller = snapshotFixture();
    smaller.work_orders = smaller.work_orders.filter((wo) => wo.id !== WO_A);
    server.use(
      answer(() => "HELD"),
      http.get("*/api/v1/mobile/bootstrap/", () => HttpResponse.json(smaller)),
    );
    await enqueue(db, "timer.start", WO_A, { work_order: WO_A });
    await syncOnce(db);
    const row = await db.snapshot.get("current");
    expect(row?.data.work_orders.map((wo) => wo.id)).toContain(WO_A);
    expect(row?.orphans).toEqual([WO_A]);
  });

  it("sans réseau, rien n'est perdu", async () => {
    server.use(http.post("*/api/v1/mobile/sync/", () => HttpResponse.error()));
    await enqueue(db, "timer.start", WO_A, { work_order: WO_A });
    const report = await syncOnce(db);
    expect(report.offline).toBe(true);
    expect((await db.outbox.toArray()).map((row) => row.status)).toEqual(["pending"]);
  });

  it("session expirée : arrêt, saisies gardées", async () => {
    server.use(
      http.post("*/api/v1/mobile/sync/", () => HttpResponse.json({}, { status: 401 })),
      http.post("*/api/v1/auth/refresh/", () => HttpResponse.json({}, { status: 401 })),
    );
    await enqueue(db, "timer.start", WO_A, { work_order: WO_A });
    const report = await syncOnce(db);
    expect(report.auth).toBe("expired");
    expect(await db.outbox.count()).toBe(1);
  });

  it("deux synchronisations lancées ensemble ne font qu'un passage", async () => {
    const sent: SentOperation[][] = [];
    server.use(
      answer(() => "APPLIED", sent),
      bootstrap(),
    );
    await enqueue(db, "timer.start", WO_A, { work_order: WO_A });
    await Promise.all([syncOnce(db), syncOnce(db)]);
    expect(sent).toHaveLength(1);
  });
});
