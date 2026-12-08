import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { addPhoto, enqueue, issues, newKey, pending, resolve } from "./outbox";
import { deleteTerrainDb, openTerrainDb, type TerrainDb } from "./db";

const USER = "0193a1b2-0000-7000-8000-0000000000c1";
const WO = "0193a1b2-0000-7000-8000-0000000000d1";

describe("File des saisies du terrain (lot 26.2)", () => {
  let db: TerrainDb;

  beforeEach(() => {
    db = openTerrainDb(USER);
  });
  afterEach(async () => {
    await deleteTerrainDb(USER);
  });

  it("garde l'ordre des saisies, chacune avec une clé neuve et son heure", async () => {
    const first = await enqueue(db, "timer.start", WO, { work_order: WO });
    const second = await enqueue(db, "timer.stop", WO, { work_order: WO });
    expect(first.key).not.toEqual(second.key);
    expect(new Date(first.at).getTime()).toBeLessThanOrEqual(new Date(second.at).getTime());
    expect((await pending(db)).map((op) => op.kind)).toEqual(["timer.start", "timer.stop"]);
  });

  it("renvoie une saisie en conflit avec une nouvelle clé selon le choix", async () => {
    const op = await enqueue(db, "part.issue", WO, { work_order: WO, quantity: "5" });
    await db.outbox.update(op.seq!, { status: "conflict" });
    expect((await issues(db)).map((row) => row.key)).toEqual([op.key]);

    await resolve(db, op.key, "partial");
    const [again] = await pending(db);
    expect(again.key).not.toEqual(op.key);
    expect(again.payload).toMatchObject({ allow_partial: true, quantity: "5" });

    await db.outbox.update(again.seq!, { status: "conflict" });
    await resolve(db, again.key, { quantity: "2" });
    const [third] = await pending(db);
    expect(third.payload).toMatchObject({ quantity: "2" });

    await db.outbox.update(third.seq!, { status: "conflict" });
    await resolve(db, third.key, "force");
    expect((await pending(db))[0].payload).toMatchObject({ force: true });
  });

  it("abandonner une DI supprime aussi ses photos", async () => {
    const request = "0193a1b2-0000-7000-8000-0000000000e1";
    const op = await enqueue(db, "request.create", request, { id: request, title: "Fuite" });
    await addPhoto(db, {
      target: "work_request",
      targetId: request,
      phase: null,
      file: new File([new Uint8Array([1, 2, 3])], "fuite.jpg", { type: "image/jpeg" }),
    });
    expect(await db.photos.count()).toBe(1);
    await resolve(db, op.key, "abandon");
    expect(await db.outbox.count()).toBe(0);
    expect(await db.photos.count()).toBe(0);
  });

  it("crée une clé UUID v4 même sans crypto.randomUUID (adresse http du réseau local)", () => {
    const original = crypto.randomUUID;
    try {
      Object.defineProperty(crypto, "randomUUID", { value: undefined, configurable: true });
      expect(newKey()).toMatch(
        /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/,
      );
    } finally {
      Object.defineProperty(crypto, "randomUUID", { value: original, configurable: true });
    }
  });

  it("garde la photo en octets avec son type", async () => {
    const photo = await addPhoto(db, {
      target: "work_order",
      targetId: WO,
      phase: "BEFORE",
      file: new File([new Uint8Array([9, 8, 7])], "avant.jpg", { type: "image/jpeg" }),
    });
    const stored = await db.photos.get(photo.key);
    expect(stored?.type).toBe("image/jpeg");
    expect(new Uint8Array(stored!.data)).toEqual(new Uint8Array([9, 8, 7]));
    expect(stored?.status).toBe("pending");
  });
});
