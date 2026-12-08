import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { workOrder, WO_ID } from "./fixtures";

const MEC = "0193a1b2-0000-7000-8000-000000000f41";
const TECH = "0193a1b2-0000-7000-8000-000000000f42";
const ITEM = "0193a1b2-0000-7000-8000-000000000f43";

const technician = { id: TECH, full_name: "Amine Mansour", site: SITE_SFX, status: "ACTIVE" };

const runningEntry = {
  id: "e1",
  employee: TECH,
  employee_name: "Amine Mansour",
  started_at: "2026-11-09T08:00:00Z",
  ended_at: null,
  hours: null,
  hourly_rate: null,
  cost: null,
  origin: "TIMER",
  comment: "",
  is_running: true,
};

describe("ressources, temps et coûts d'un OT", () => {
  let posted: Record<string, unknown[]>;
  let entries: object[];

  beforeEach(() => {
    tokenStore.set("token");
    posted = { assignments: [], parts: [], start: [], stop: [], entries: [], downtime: [] };
    entries = [];
    const record =
      (key: string, status = 201, response: (body: object) => object = (b) => b) =>
      async ({ request }: { request: Request }) => {
        const body = (await request.json()) as object;
        posted[key].push(body);
        return HttpResponse.json({ id: `${key}-1`, ...response(body) }, { status });
      };
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/employees/me/", () => HttpResponse.json(technician)),
      http.get("*/api/v1/work-orders/:id/transitions/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/assignments/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/parts/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/tools/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/services/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/time-entries/", () => HttpResponse.json(entries)),
      http.post(
        "*/api/v1/work-orders/:id/assignments/",
        record("assignments", 201, (b) => ({ ...b, warnings: [], trade_name: "Mécanique" })),
      ),
      http.post("*/api/v1/work-orders/:id/parts/", record("parts")),
      http.post("*/api/v1/work-orders/:id/timer/start/", async () => {
        posted.start.push({});
        entries = [runningEntry];
        return HttpResponse.json(runningEntry, { status: 201 });
      }),
      http.post("*/api/v1/work-orders/:id/timer/stop/", async () => {
        posted.stop.push({});
        entries = [
          { ...runningEntry, ended_at: "2026-11-09T10:00:00Z", hours: "2.00", is_running: false },
        ];
        return HttpResponse.json(entries[0]);
      }),
      http.post("*/api/v1/work-orders/:id/time-entries/", record("entries")),
      http.get("*/api/v1/work-orders/:id/costs/", () =>
        HttpResponse.json({
          planned: { labor: "148.000", parts: "24.800", services: "200.000", total: "372.800" },
          actual: { labor: "37.000", parts: "24.800", services: "0.000", total: "61.800" },
          production_loss: "2550.000",
          downtime_hours: 3,
          downtime_cost_per_hour: "850.000",
          incomplete: [],
          labor_cost_visible: true,
        }),
      ),
      http.get("*/api/v1/work-orders/:id/", () =>
        HttpResponse.json(
          workOrder({ base_state: "IN_PROGRESS", actual_start: "2026-11-09T07:00:00Z" }),
        ),
      ),
      http.get("*/api/v1/trades/", () =>
        HttpResponse.json(page([{ id: MEC, code: "MEC", name: "Mécanique" }])),
      ),
      http.get("*/api/v1/employees/", () => HttpResponse.json(page([technician]))),
      http.get("*/api/v1/lookups/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/items/", () =>
        HttpResponse.json(
          page([{ id: ITEM, code: "HYD-JNT-00001", name: "Joint de vérin 80 mm" }]),
        ),
      ),
      http.get("*/api/v1/items/by-reference/", () => HttpResponse.json([])),
    );
  });

  async function openTab(name: RegExp | string) {
    const view = renderWithRouter(`/work-orders/${WO_ID}`);
    await view.user.click(await screen.findByRole("tab", { name }));
    return view;
  }

  it("ajoute un besoin de main d'œuvre", async () => {
    const { user } = await openTab("Ressources");
    const labour = await screen.findByRole("region", { name: "Main d'œuvre prévue" });
    await user.selectOptions(within(labour).getByLabelText("Métier"), MEC);
    await user.type(within(labour).getByLabelText("Heures prévues"), "4");
    await user.clear(within(labour).getByLabelText("Effectif"));
    await user.type(within(labour).getByLabelText("Effectif"), "2");
    await user.click(within(labour).getByRole("button", { name: "Ajouter" }));
    await waitFor(() => expect(posted.assignments).toHaveLength(1));
    expect(posted.assignments[0]).toMatchObject({ trade: MEC, planned_hours: "4", headcount: 2 });
  });

  it("signale une affectation à réaffecter après une absence (règle 15)", async () => {
    server.use(
      http.get("*/api/v1/work-orders/:id/assignments/", () =>
        HttpResponse.json([
          {
            id: "as1",
            trade: MEC,
            trade_name: "Mécanique",
            employee: TECH,
            employee_name: "Amine Mansour",
            planned_hours: "4.00",
            headcount: 1,
            scheduled_start: "2026-11-20T08:00:00+01:00",
            scheduled_end: "2026-11-20T12:00:00+01:00",
            to_reassign: true,
            to_reassign_reason: "Absence du 19/11 au 21/11",
            planned_cost: null,
            warnings: [],
          },
        ]),
      ),
    );
    await openTab("Ressources");
    const labour = await screen.findByRole("region", { name: "Main d'œuvre prévue" });
    const badge = await within(labour).findByText("À réaffecter");
    expect(badge).toHaveAttribute("title", "Absence du 19/11 au 21/11");
  });

  it("ajoute une pièce du catalogue avec sa quantité utilisée", async () => {
    const { user } = await openTab("Ressources");
    const parts = await screen.findByRole("region", { name: "Pièces" });
    await user.type(within(parts).getByRole("combobox"), "joint");
    await user.click(await within(parts).findByRole("option", { name: /HYD-JNT-00001/ }));
    await user.type(within(parts).getByLabelText("Quantité prévue"), "2");
    await user.type(within(parts).getByLabelText("Quantité utilisée"), "2");
    await user.click(within(parts).getByRole("button", { name: "Ajouter" }));
    await waitFor(() => expect(posted.parts).toHaveLength(1));
    expect(posted.parts[0]).toMatchObject({
      item: ITEM,
      quantity_planned: "2",
      quantity_used: "2",
    });
  });

  it("démarre le chronomètre puis le met en pause", async () => {
    const { user } = await openTab("Temps & arrêt");
    await user.click(await screen.findByRole("button", { name: "Démarrer le chronomètre" }));
    await waitFor(() => expect(posted.start).toHaveLength(1));
    await user.click(await screen.findByRole("button", { name: "Pause" }));
    await waitFor(() => expect(posted.stop).toHaveLength(1));
  });

  it("signale un chronomètre déjà en cours sur un autre OT", async () => {
    server.use(
      http.post("*/api/v1/work-orders/:id/timer/start/", () =>
        HttpResponse.json(
          {
            type: "business_rule",
            code: "timer_running",
            detail: "Un chronomètre est déjà en cours sur OT-2026-00099.",
            errors: {},
          },
          { status: 400 },
        ),
      ),
    );
    const { user } = await openTab("Temps & arrêt");
    await user.click(await screen.findByRole("button", { name: "Démarrer le chronomètre" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("OT-2026-00099");
  });

  it("saisit 2,5 h à la main", async () => {
    const { user } = await openTab("Temps & arrêt");
    const form = await screen.findByRole("region", { name: "Saisie manuelle" });
    await user.selectOptions(within(form).getByLabelText("Personne"), TECH);
    await user.type(within(form).getByLabelText("Début"), "2026-11-09T08:00");
    await user.type(within(form).getByLabelText("Heures"), "2,5");
    await user.click(within(form).getByRole("button", { name: "Ajouter les heures" }));
    await waitFor(() => expect(posted.entries).toHaveLength(1));
    expect(posted.entries[0]).toMatchObject({ employee: TECH, hours: "2.5" });
  });

  it("affiche les coûts prévus et réels, la perte de production à part", async () => {
    await openTab("Coûts");
    const table = await screen.findByRole("table", { name: "Coûts de l'OT" });
    expect(within(table).getByRole("row", { name: /Total/ })).toHaveTextContent("372,800");
    expect(within(table).getByRole("row", { name: /Total/ })).toHaveTextContent("61,800");
    expect(screen.getByText(/Perte de production/)).toHaveTextContent("2 550,000");
  });
});

describe("activité d'une personne", () => {
  it("liste ses OT et ses heures", async () => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/employees/:id/", () =>
        HttpResponse.json({
          id: TECH,
          site: SITE_SFX,
          site_code: "SFX",
          employee_number: "M0006",
          first_name: "Amine",
          last_name: "Mansour",
          full_name: "Amine Mansour",
          trades: [],
          status: "ACTIVE",
          is_external: false,
          standard_cost: null,
          updated_at: "2026-11-09T08:00:00Z",
        }),
      ),
      http.get("*/api/v1/employees/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/work-orders/", ({ request }) => {
        expect(new URL(request.url).searchParams.get("employee")).toBe(TECH);
        return HttpResponse.json(page([workOrder({ employee_hours: "3.50" })]));
      }),
      http.get("*/api/v1/teams/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/departments/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/job-titles/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/trades/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
    );
    const { user } = renderWithRouter(`/employees/${TECH}`);
    await user.click(await screen.findByRole("tab", { name: "Activité" }));
    const row = (await screen.findByRole("link", { name: "OT-2026-00142" })).closest("tr");
    expect(row).toHaveTextContent("3,50");
  });
});
