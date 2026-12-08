import { delay, http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { server } from "@/test/server";
import { api } from "./client";

describe("client API", () => {
  beforeEach(() => tokenStore.set("expired"));

  it("rafraîchit le jeton une seule fois et rejoue les requêtes simultanées", async () => {
    let refreshCalls = 0;
    server.use(
      http.post("*/api/v1/auth/refresh/", async () => {
        refreshCalls += 1;
        await delay(50);
        return HttpResponse.json({ access: "fresh" });
      }),
      http.get("*/api/v1/me/", ({ request }) =>
        request.headers.get("Authorization") === "Bearer fresh"
          ? HttpResponse.json({ email: "admin@demo.gmao" })
          : HttpResponse.json({ detail: "Jeton expiré." }, { status: 401 }),
      ),
    );

    const [first, second] = await Promise.all([api.GET("/api/v1/me/"), api.GET("/api/v1/me/")]);

    expect(first.response.status).toBe(200);
    expect(second.response.status).toBe(200);
    expect(refreshCalls).toBe(1);
    expect(tokenStore.get()).toBe("fresh");
  });

  it("vide la session quand le rafraîchissement échoue", async () => {
    server.use(
      http.post("*/api/v1/auth/refresh/", () => HttpResponse.json({}, { status: 401 })),
      http.get("*/api/v1/me/", () => HttpResponse.json({}, { status: 401 })),
    );

    const { response } = await api.GET("/api/v1/me/");

    expect(response.status).toBe(401);
    expect(tokenStore.get()).toBeNull();
  });

  it("envoie le jeton d'accès courant", async () => {
    tokenStore.set("abc");
    server.use(
      http.get("*/api/v1/me/", ({ request }) =>
        HttpResponse.json({ auth: request.headers.get("Authorization") }),
      ),
    );

    const { data } = await api.GET("/api/v1/me/");

    expect(data).toEqual({ auth: "Bearer abc" });
  });
});
