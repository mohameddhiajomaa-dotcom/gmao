import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { machine, MACHINE_ID, pressFamily } from "./fixtures";

const PLAN = "0193a1b2-0000-7000-8000-00000000b001";

const maintenance = {
  can_edit: true,
  plans: [
    {
      id: PLAN,
      code: "PM-PR-400-1",
      name: "Visite mensuelle",
      target_code: "PR-400",
      job_plan_code: "GM-PRS-M",
      job_plan_name: "Visite mensuelle presse",
      periodicity: "Tous les 1 mois",
      periodicity_days: 30,
      next_due_date: "2026-12-01",
      last_completed_on: "2026-11-03",
      opportunity_days: 2,
      opportunity_meter: null,
      meter_unit: null,
      priority: 3,
      status: "ACTIVE",
      tasks: [
        {
          sequence: 1,
          description: "Contrôler l'huile hydraulique",
          trade_name: "Hydraulique",
          tool_label: "Réfractomètre",
          duration_hours: "0.50",
          headcount: 1,
          priority: 2,
        },
        {
          sequence: 2,
          description: "Resserrer les colonnes",
          trade_name: "Hydraulique",
          tool_label: "Clé dynamométrique",
          duration_hours: "1.00",
          headcount: 2,
          priority: null,
        },
      ],
      parts: [
        { item_code: "ROUL-6204", item_name: "Roulement 6204", quantity: "2.000", unit: "U" },
      ],
    },
    {
      ...{ id: "0193a1b2-0000-7000-8000-00000000b002", code: "PM-PR-400-2", name: "Graissage" },
      target_code: "PR-400",
      job_plan_code: "GM-GR",
      job_plan_name: "Graissage",
      periodicity: "Tous les 1 semaines",
      periodicity_days: 7,
      next_due_date: "2026-01-05",
      last_completed_on: null,
      opportunity_days: null,
      opportunity_meter: null,
      meter_unit: null,
      priority: 3,
      status: "ACTIVE",
      tasks: [],
      parts: [],
    },
  ],
};

describe("onglet Gamme de maintenance (bloc 3.2)", () => {
  let patches: Record<string, unknown>[];

  beforeEach(() => {
    tokenStore.set("token");
    patches = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/assets/tree/", () => HttpResponse.json([])),
      http.get("*/api/v1/assets/:id/", () => HttpResponse.json(machine())),
      http.get("*/api/v1/assets/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/assets/:id/criticality-assessments/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/asset-classes/", () => HttpResponse.json(page([pressFamily]))),
      http.get("*/api/v1/asset-classes/:id/", () => HttpResponse.json(pressFamily)),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/units/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/assets/:id/maintenance/", () => HttpResponse.json(maintenance)),
      http.patch("*/api/v1/pm-plans/:id/opportunity/", async ({ request }) => {
        patches.push((await request.json()) as Record<string, unknown>);
        return HttpResponse.json({ id: PLAN });
      }),
    );
  });

  async function openTab() {
    const view = renderWithRouter(`/assets/${MACHINE_ID}`);
    await view.user.click(await screen.findByRole("tab", { name: "Gamme de maintenance" }));
    return view;
  }

  it("montre un tableau à colonnes : échéancier, gamme, actions, pièces, métiers, outillage, marge", async () => {
    await openTab();
    const schedule = await screen.findByRole("table", { name: "Échéancier" });
    const headers = within(schedule)
      .getAllByRole("columnheader")
      .map((cell) => cell.textContent);
    expect(headers).toEqual([
      "Échéancier",
      "Gamme",
      "Actions",
      "Pièces de rechange",
      "Métiers",
      "Outillage",
      "Marge avant échéance",
    ]);
    const row = within(schedule).getByRole("row", { name: /PM-PR-400-1/ });
    expect(row).toHaveTextContent("01/12/2026");
    expect(row).toHaveTextContent("Dernière : 03/11/2026");
    expect(row).toHaveTextContent("Tous les 1 mois");
    expect(row).toHaveTextContent("GM-PRS-M");
    expect(row).toHaveTextContent("1. Contrôler l'huile hydraulique · 0,5 h");
    expect(row).toHaveTextContent("ROUL-6204 Roulement 6204 × 2 U");
    expect(row).toHaveTextContent("Hydraulique × 2 · 1,5 h");
    expect(row).toHaveTextContent("Réfractomètre");
    expect(row).toHaveTextContent("Clé dynamométrique");
    const empty = within(schedule).getByRole("row", { name: /PM-PR-400-2/ });
    expect(within(empty).getAllByText("—").length).toBeGreaterThanOrEqual(4);
    expect(within(empty).getByText("05/01/2026")).toHaveClass("text-destructive");
  });

  it("enregistre la marge et prévient au-delà de 15 % de la périodicité", async () => {
    const { user } = await openTab();
    const margin = await screen.findByLabelText("Marge avant échéance de PM-PR-400-1 (jours)");
    await user.clear(margin);
    await user.type(margin, "6");
    expect(screen.getByText(/plus de 15 % de la périodicité/)).toBeInTheDocument();
    await user.clear(margin);
    await user.type(margin, "4");
    await user.click(screen.getByRole("button", { name: "Enregistrer la marge de PM-PR-400-1" }));
    await waitFor(() => expect(patches).toEqual([{ opportunity_days: 4 }]));
  });
});
