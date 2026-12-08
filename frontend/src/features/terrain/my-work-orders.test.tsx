import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { server } from "@/test/server";
import { WO_A } from "./fixtures";
import { lastUser } from "./offline/session";
import { cleanupTerrain, renderTerrain } from "./test-utils";

describe("Application terrain : Mes OT (lot 26.3)", () => {
  afterEach(async () => {
    vi.restoreAllMocks();
    await cleanupTerrain();
  });

  it("classe les OT : en cours, du jour, puis les 7 prochains jours", async () => {
    await renderTerrain("/terrain");
    const inProgress = await screen.findByRole("region", { name: "En cours" });
    expect(within(inProgress).getByText("OT-2026-00142")).toBeInTheDocument();
    expect(within(inProgress).getByText(/Chrono en cours · 01:1\d:\d\d/)).toBeInTheDocument();
    const today = screen.getByRole("region", { name: "Aujourd'hui et en retard" });
    expect(within(today).getByText("OT-2026-00151")).toBeInTheDocument();
    expect(within(today).getByText("PR-250 — Presse 250 t")).toBeInTheDocument();
    expect(within(today).getByText("Bât. B › Emboutissage")).toBeInTheDocument();
    const upcoming = screen.getByRole("region", { name: "À venir (7 jours)" });
    expect(within(upcoming).getByText("OT-2026-00160")).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Navigation du terrain" })).toBeInTheDocument();
  });

  it("montre les saisies en attente sur la carte et dans la barre du bas", async () => {
    await renderTerrain("/terrain", {
      ops: [
        {
          key: "k1",
          kind: "work_order.start",
          entity: WO_A,
          at: new Date().toISOString(),
          payload: { work_order: WO_A },
          status: "pending",
          createdAt: new Date().toISOString(),
        },
      ],
    });
    const card = await screen.findByRole("link", { name: /OT-2026-00151/ });
    expect(within(card).getByText("1 en attente")).toBeInTheDocument();
    expect(within(card).getByText("En cours")).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Navigation du terrain" });
    expect(within(nav).getByText("1")).toBeInTheDocument();
  });

  it("s'ouvre sans réseau avec le dernier utilisateur et le bandeau hors-ligne", async () => {
    vi.spyOn(navigator, "onLine", "get").mockReturnValue(false);
    const ready = await renderTerrain("/terrain");
    tokenStore.set(null);
    server.use(http.post("*/api/v1/auth/refresh/", () => HttpResponse.error()));
    await ready.router.invalidate();
    expect(
      await screen.findByText("Hors-ligne : vos saisies seront envoyées au retour du réseau."),
    ).toBeInTheDocument();
    expect(await screen.findByText("OT-2026-00151")).toBeInTheDocument();
    expect(ready.router.state.location.pathname).toBe("/terrain");
  });

  it("renvoie vers la connexion sans session ni dernier utilisateur", async () => {
    const ready = await renderTerrain("/terrain");
    lastUser.clear();
    tokenStore.set(null);
    server.use(http.post("*/api/v1/auth/refresh/", () => HttpResponse.json({}, { status: 401 })));
    await ready.router.navigate({ to: "/terrain/sync" });
    await vi.waitFor(() => expect(ready.router.state.location.pathname).toBe("/login"));
  });
});
