import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const ALERT = "0193a1b2-0000-7000-8000-000000000f71";
const MACHINE = "0193a1b2-0000-7000-8000-000000000f72";

describe("widget de la phase 4 (lot 27.1)", () => {
  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/work-requests/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/dashboard/", () =>
        HttpResponse.json({
          widgets: [
            { code: "open_alerts", title: "Alertes ouvertes", visible: true, fields: ["site"] },
          ],
        }),
      ),
      http.get("*/api/v1/dashboard/widgets/:code/", () =>
        HttpResponse.json({
          code: "open_alerts",
          title: "Alertes ouvertes",
          total: 1,
          values: [],
          items: [
            {
              id: ALERT,
              kind: "measurement_alert",
              code: "PR-250",
              title: "Vibration palier moteur",
              detail: "8.2 mm/s",
              state: "ALARM",
              state_label: "Alarme",
              color: "#dc2626",
              date: null,
              overdue: false,
            },
          ],
        }),
      ),
    );
  });

  it("« Alertes ouvertes » mène à la page Surveillance", async () => {
    renderWithRouter("/");
    const card = await screen.findByRole("region", { name: "Alertes ouvertes" });
    expect(await within(card).findByRole("link", { name: /PR-250/ })).toHaveAttribute(
      "href",
      `/monitoring?alert=${ALERT}`,
    );
    expect(within(card).getByRole("link", { name: "Voir tout (1)" })).toHaveAttribute(
      "href",
      "/monitoring",
    );
  });

  it("« Santé des machines » mène à l'onglet Santé de la machine et à la matrice (lot 28)", async () => {
    server.use(
      http.get("*/api/v1/dashboard/", () =>
        HttpResponse.json({
          widgets: [
            { code: "machine_health", title: "Santé des machines", visible: true, fields: [] },
          ],
        }),
      ),
      http.get("*/api/v1/dashboard/widgets/:code/", () =>
        HttpResponse.json({
          code: "machine_health",
          title: "Santé des machines",
          total: 3,
          values: [],
          items: [
            {
              id: MACHINE,
              kind: "asset",
              code: "PR-400",
              title: "Presse 400 t",
              detail: "Santé 32 · criticité A",
              state: "CRITICAL",
              state_label: "À traiter",
              color: "#dc2626",
              date: null,
              overdue: false,
            },
          ],
        }),
      ),
    );
    renderWithRouter("/");
    const card = await screen.findByRole("region", { name: "Santé des machines" });
    expect(await within(card).findByRole("link", { name: /PR-400/ })).toHaveAttribute(
      "href",
      `/assets/${MACHINE}?tab=health`,
    );
    expect(within(card).getByRole("link", { name: "Voir tout (3)" })).toHaveAttribute(
      "href",
      "/health",
    );
  });

  it("« Prédictif » mène à l'onglet Santé de la machine (lot 29.1)", async () => {
    server.use(
      http.get("*/api/v1/dashboard/", () =>
        HttpResponse.json({
          widgets: [{ code: "predictive", title: "Prédictif", visible: true, fields: [] }],
        }),
      ),
      http.get("*/api/v1/dashboard/widgets/:code/", () =>
        HttpResponse.json({
          code: "predictive",
          title: "Prédictif",
          total: 2,
          values: [],
          items: [
            {
              id: MACHINE,
              kind: "asset",
              code: "CP-01",
              title: "Compresseur",
              detail: "TEMP-1 : seuil d'alarme dans ≈ 27 j",
              state: "RUL",
              state_label: "Seuil proche",
              color: "#d97706",
              date: null,
              overdue: false,
            },
          ],
        }),
      ),
    );
    renderWithRouter("/");
    const card = await screen.findByRole("region", { name: "Prédictif" });
    expect(await within(card).findByRole("link", { name: /CP-01/ })).toHaveAttribute(
      "href",
      `/assets/${MACHINE}?tab=health`,
    );
    expect(within(card).getByRole("link", { name: "Voir tout (2)" })).toHaveAttribute(
      "href",
      "/health",
    );
  });
});
