import { QueryClient } from "@tanstack/react-query";
import Dexie from "dexie";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture } from "@/test/fixtures";
import { server } from "@/test/server";
import { enqueue } from "./outbox";
import { checkSession, lastUser, signOutTerrain } from "./session";
import { openTerrainDb } from "./db";

describe("Session du terrain (lot 26.2)", () => {
  let queryClient: QueryClient;

  beforeEach(() => {
    queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    tokenStore.set(null);
    lastUser.clear();
  });
  afterEach(() => lastUser.clear());

  it("sans réseau, ouvre avec le dernier utilisateur du téléphone", async () => {
    lastUser.set({ id: meFixture.id, full_name: meFixture.full_name });
    server.use(http.post("*/api/v1/auth/refresh/", () => HttpResponse.error()));
    expect(await checkSession(queryClient)).toEqual({
      state: "offline",
      user: { id: meFixture.id, full_name: meFixture.full_name },
    });
  });

  it("sans réseau ni dernier utilisateur : connexion demandée", async () => {
    server.use(http.post("*/api/v1/auth/refresh/", () => HttpResponse.error()));
    expect(await checkSession(queryClient)).toEqual({ state: "anonymous" });
  });

  it("session refusée par le serveur : connexion demandée, même avec un dernier utilisateur", async () => {
    lastUser.set({ id: meFixture.id, full_name: meFixture.full_name });
    server.use(http.post("*/api/v1/auth/refresh/", () => HttpResponse.json({}, { status: 401 })));
    expect(await checkSession(queryClient)).toEqual({ state: "anonymous" });
  });

  it("en ligne : le profil, retenu comme dernier utilisateur", async () => {
    tokenStore.set("token");
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)));
    const session = await checkSession(queryClient);
    expect(session.state).toBe("online");
    expect(lastUser.get()).toEqual({ id: meFixture.id, full_name: meFixture.full_name });
  });

  it("un autre utilisateur : la base du précédent est effacée seulement si elle est vide", async () => {
    tokenStore.set("token");
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)));
    const empty = openTerrainDb("previous-empty");
    await empty.snapshot.put({ id: "current", data: {} as never, fetchedAt: "" });
    lastUser.set({ id: "previous-empty", full_name: "Ancien" });
    await checkSession(queryClient);
    expect(await Dexie.exists("gmao-terrain-previous-empty")).toBe(false);

    const busy = openTerrainDb("previous-busy");
    await enqueue(busy, "timer.start", "wo", { work_order: "wo" });
    lastUser.set({ id: "previous-busy", full_name: "Ancien" });
    await checkSession(queryClient);
    expect(await Dexie.exists("gmao-terrain-previous-busy")).toBe(true);
    expect(lastUser.get()?.id).toBe(meFixture.id);
  });

  it("se déconnecter avec des saisies non envoyées demande confirmation", async () => {
    tokenStore.set("token");
    lastUser.set({ id: meFixture.id, full_name: meFixture.full_name });
    const db = openTerrainDb(meFixture.id);
    await enqueue(db, "timer.start", "wo", { work_order: "wo" });
    let logout = 0;
    server.use(
      http.post("*/api/v1/auth/logout/", () => {
        logout += 1;
        return HttpResponse.json({});
      }),
    );
    const refuse = vi.fn(async () => false);
    expect(await signOutTerrain(queryClient, refuse)).toBe(false);
    expect(refuse).toHaveBeenCalledWith(1);
    expect(logout).toBe(0);
    const accept = vi.fn(async () => true);
    expect(await signOutTerrain(queryClient, accept)).toBe(true);
    expect(logout).toBe(1);
    expect(lastUser.get()).toBeNull();
    expect(await openTerrainDb(meFixture.id).outbox.count()).toBe(0);
  });
});
