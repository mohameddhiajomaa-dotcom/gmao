import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { workOrder, WO_ID } from "@/features/work-orders/fixtures";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const INCIDENT = "0193a1b2-0000-7000-8000-000000000e81";
const PERSON = "0193a1b2-0000-7000-8000-000000000e82";

function incident(overrides: Record<string, unknown> = {}) {
  return {
    id: INCIDENT,
    code: "INC-2026-00001",
    site: SITE_SFX,
    site_code: "SFX",
    work_order: WO_ID,
    work_order_code: "OT-2026-00042",
    asset: null,
    asset_code: "PR-400",
    asset_name: "Presse 400 t",
    incident_type: "NEAR_MISS",
    severity: "HIGH",
    occurred_at: "2026-11-20T08:30:00Z",
    declared_by_name: "Amine Mansour",
    involved: [PERSON],
    involved_names: ["Amine Mansour"],
    description: "Flexible hydraulique éclaté à côté de l'opérateur.",
    immediate_actions: "Zone balisée.",
    status: "OPEN",
    causes: "",
    corrective_actions: "",
    analysed_at: null,
    analysed_by_name: null,
    closed_at: null,
    closed_by_name: null,
    created_at: "2026-11-20T09:00:00Z",
    ...overrides,
  };
}

function capture(path: string, reply: () => object, status = 200) {
  const calls: unknown[] = [];
  server.use(
    http.post(`*/api/v1/${path}`, async ({ request }) => {
      const text = await request.text();
      calls.push(text ? JSON.parse(text) : null);
      return HttpResponse.json(reply(), { status });
    }),
  );
  return calls;
}

describe("incidents et presque-accidents (lot 23.2)", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/safety-incidents/", () => HttpResponse.json(page([incident()]))),
      http.get("*/api/v1/work-requests/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/work-orders/:id/transitions/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/", () => HttpResponse.json(workOrder())),
      http.get("*/api/v1/work-orders/:id/loto-steps/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/permits/", () => HttpResponse.json([])),
      http.get("*/api/v1/lookups/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/employees/", () =>
        HttpResponse.json(page([{ id: PERSON, full_name: "Amine Mansour" }])),
      ),
    );
  });

  it("analyse un incident depuis la page Incidents", async () => {
    const analysed = capture("safety-incidents/:id/analyse/", () =>
      incident({ status: "ANALYSED" }),
    );
    const { user } = renderWithRouter("/safety/incidents");
    const table = await screen.findByRole("table", { name: "Incidents et presque-accidents" });
    const row = within(table).getByRole("row", { name: /INC-2026-00001/ });
    expect(row).toHaveTextContent("Presque-accident");
    expect(row).toHaveTextContent("Élevée");
    await user.click(within(row).getByRole("button", { name: "INC-2026-00001" }));
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("Flexible hydraulique éclaté");
    await user.type(within(dialog).getByLabelText("Causes"), "Flexible hors d'âge");
    await user.type(
      within(dialog).getByLabelText("Actions correctives"),
      "Remplacer les flexibles tous les 5 ans",
    );
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer l'analyse" }));
    await waitFor(() =>
      expect(analysed).toEqual([
        {
          causes: "Flexible hors d'âge",
          corrective_actions: "Remplacer les flexibles tous les 5 ans",
        },
      ]),
    );
  });

  it("déclare un presque-accident depuis l'onglet Sécurité de l'OT", async () => {
    const declared = capture("safety-incidents/", () => incident(), 201);
    const { user } = renderWithRouter(`/work-orders/${WO_ID}`);
    await user.click(await screen.findByRole("tab", { name: /Sécurité/ }));
    await user.click(await screen.findByRole("button", { name: "Déclarer un incident" }));
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("Sans donnée médicale");
    await user.type(
      within(dialog).getByLabelText("Ce qui s'est passé"),
      "Clé tombée de la passerelle",
    );
    await user.click(await within(dialog).findByRole("checkbox", { name: "Amine Mansour" }));
    await user.click(within(dialog).getByRole("button", { name: "Déclarer un incident" }));
    await waitFor(() => expect(declared).toHaveLength(1));
    expect(declared[0]).toMatchObject({
      work_order: WO_ID,
      incident_type: "NEAR_MISS",
      severity: "MEDIUM",
      description: "Clé tombée de la passerelle",
      involved: [PERSON],
    });
  });
});
