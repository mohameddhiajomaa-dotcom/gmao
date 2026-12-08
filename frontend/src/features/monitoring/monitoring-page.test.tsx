import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { ALERT, POINT, POINT_2, alertFixture, pointFixture } from "./fixtures";

describe("page Surveillance (lot 27.1)", () => {
  let actions: { action: string; body: unknown }[];
  let rounds: unknown[];
  let imports: number;

  beforeEach(() => {
    tokenStore.set("token");
    actions = [];
    rounds = [];
    imports = 0;
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/work-requests/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/measurement-alerts/", () => HttpResponse.json(page([alertFixture()]))),
      http.post("*/api/v1/measurement-alerts/:id/:action/", async ({ params, request }) => {
        const text = await request.text();
        actions.push({ action: String(params.action), body: text ? JSON.parse(text) : null });
        return HttpResponse.json(
          alertFixture({ status: params.action === "close" ? "CLOSED" : "ACKNOWLEDGED" }),
        );
      }),
      http.get("*/api/v1/measurement-points/", () =>
        HttpResponse.json(
          page([
            pointFixture(),
            pointFixture({
              id: POINT_2,
              code: "TEMP-1",
              name: "Température huile",
              last_status: "NORMAL",
              last_value: "52.0000",
              unit_code: "°C",
              open_alert: null,
            }),
          ]),
        ),
      ),
      http.post("*/api/v1/measurements/round/", async ({ request }) => {
        rounds.push(await request.json());
        return HttpResponse.json({ created: 1 }, { status: 201 });
      }),
      http.post("*/api/v1/measurements/import/", () => {
        imports += 1;
        return HttpResponse.json({
          created: 3,
          skipped: 1,
          errors: [{ line: 5, message: "Point inconnu : PR-250 / XXX." }],
        });
      }),
    );
  });

  it("alertes : acquitter, puis clore avec un commentaire", async () => {
    const { user } = renderWithRouter("/monitoring");
    const row = await screen.findByRole("row", { name: /PR-250/ });
    expect(within(row).getByText("Vibration palier moteur")).toBeInTheDocument();
    expect(within(row).getByText("Alarme")).toBeInTheDocument();
    expect(within(row).getByText("DI-2026-00099")).toBeInTheDocument();
    await user.click(within(row).getByRole("button", { name: "Acquitter" }));
    await waitFor(() => expect(actions[0]?.action).toBe("acknowledge"));
    await user.click(
      within(screen.getByRole("row", { name: /PR-250/ })).getByRole("button", { name: "Clore" }),
    );
    const dialog = await screen.findByRole("dialog");
    await user.type(
      within(dialog).getByLabelText("Ce qui a été fait ou constaté"),
      "Roulement changé",
    );
    await user.click(within(dialog).getByRole("button", { name: "Clore l'alerte" }));
    await waitFor(() =>
      expect(actions[1]).toEqual({ action: "close", body: { comment: "Roulement changé" } }),
    );
    expect(ALERT).toBeTruthy();
  });

  it("tournée : une valeur par point, envoyée en une fois", async () => {
    const { user } = renderWithRouter("/monitoring?tab=round");
    await user.selectOptions(await screen.findByLabelText("Site de la tournée"), SITE_SFX);
    const value = await screen.findByLabelText("Valeur VIB-1 (PR-250)");
    await user.type(value, "3,2");
    await user.click(screen.getByRole("button", { name: "Enregistrer la tournée" }));
    await waitFor(() =>
      expect(rounds).toEqual([{ site: SITE_SFX, rows: [{ point: POINT, value: "3,2" }] }]),
    );
  });

  it("import CSV : le rapport des lignes", async () => {
    const { user } = renderWithRouter("/monitoring?tab=import");
    await user.selectOptions(await screen.findByLabelText("Site du fichier"), SITE_SFX);
    await user.upload(
      screen.getByLabelText("Fichier CSV"),
      new File(["PR-250;VIB-1;3,1;2026-11-20 08:00\n"], "releves.csv", { type: "text/csv" }),
    );
    await user.click(screen.getByRole("button", { name: "Importer" }));
    expect(await screen.findByText("3 relevés importés, 1 déjà reçu")).toBeInTheDocument();
    expect(screen.getByText("Ligne 5 : Point inconnu : PR-250 / XXX.")).toBeInTheDocument();
    expect(imports).toBe(1);
  });
});
