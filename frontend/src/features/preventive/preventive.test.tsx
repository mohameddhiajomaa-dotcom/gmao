import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, SITE_SFX, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const GAMME = "0193a1b2-0000-7000-8000-000000000c51";
const PLAN = "0193a1b2-0000-7000-8000-000000000c52";
const MACHINE = "0193a1b2-0000-7000-8000-000000000c53";
const PREV = "0193a1b2-0000-7000-8000-000000000c54";
const WO = "0193a1b2-0000-7000-8000-000000000c55";

const gamme = {
  id: GAMME,
  code: "GM-PRS",
  name: "Visite presse",
  description: "",
  asset_class: null,
  asset_class_name: null,
  estimated_hours: "1.50",
  safety_instructions: "",
  requires_loto: true,
  status: "ACTIVE",
  tasks: [],
  parts: [],
  skills: [],
  plan_count: 1,
};

const plan = {
  id: PLAN,
  site: SITE_SFX,
  site_code: "SFX",
  code: "PM-PRS",
  name: "Visite mensuelle presse",
  job_plan: GAMME,
  job_plan_code: "GM-PRS",
  job_plan_name: "Visite presse",
  asset: MACHINE,
  location: null,
  target_code: "PR-400",
  target_name: "Presse 400 t",
  wo_type: PREV,
  priority: 3,
  team: null,
  team_name: null,
  lead_time_days: 7,
  skip_if_open: true,
  status: "ACTIVE",
  last_completed_on: null,
  next_due_date: "2026-12-01",
  open_work_orders: 0,
  triggers: [
    {
      trigger_type: "TIME",
      interval_value: 1,
      interval_unit: "MONTH",
      schedule_mode: "FIXED",
      anchor_date: "2026-12-01",
      meter: null,
      meter_code: null,
      meter_interval: null,
      last_meter_value: null,
    },
  ],
};

const dayOffset = (days: number) => {
  const date = new Date();
  date.setDate(date.getDate() + days);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
};

describe("préventif", () => {
  let posted: Record<string, unknown[]>;
  let planQueries: URLSearchParams[];

  beforeEach(() => {
    posted = { jobPlans: [], plans: [], generate: [], suspend: [] };
    planQueries = [];
    tokenStore.set("token");
    setCurrentSite(SITE_SFX);
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/job-plans/", () => HttpResponse.json(page([gamme]))),
      http.get("*/api/v1/pm-plans/", ({ request }) => {
        planQueries.push(new URL(request.url).searchParams);
        return HttpResponse.json(
          page([
            plan,
            {
              ...plan,
              id: "late",
              code: "PM-LATE",
              name: "Graissage convoyeur",
              next_due_date: dayOffset(-3),
            },
            { ...plan, id: "soon", code: "PM-SOON", next_due_date: dayOffset(2) },
          ]),
        );
      }),
      http.get("*/api/v1/pm-plans/summary/", () =>
        HttpResponse.json({ overdue: 1, week: 1, month: 2, suspended: 0 }),
      ),
      http.post("*/api/v1/pm-plans/:id/suspend/", ({ params }) => {
        posted.suspend.push(params.id);
        return HttpResponse.json({ ...plan, status: "SUSPENDED" });
      }),
      http.get("*/api/v1/trades/", () =>
        HttpResponse.json(page([{ id: "t1", code: "MEC", name: "Mécanique" }])),
      ),
      http.get("*/api/v1/skills/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/items/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/assets/", () =>
        HttpResponse.json(page([{ id: MACHINE, code: "PR-400", name: "Presse 400 t" }])),
      ),
      http.get("*/api/v1/lookups/", () =>
        HttpResponse.json(page([{ id: PREV, code: "PREV", label_fr: "Préventif systématique" }])),
      ),
      http.get("*/api/v1/meters/", () => HttpResponse.json(page([]))),
      http.post("*/api/v1/job-plans/", async ({ request }) => {
        const body = (await request.json()) as object;
        posted.jobPlans.push(body);
        return HttpResponse.json(
          { ...gamme, ...body, id: "new", status: "DRAFT" },
          { status: 201 },
        );
      }),
      http.post("*/api/v1/pm-plans/", async ({ request }) => {
        const body = (await request.json()) as object;
        posted.plans.push(body);
        return HttpResponse.json({ ...plan, ...body, id: "new" }, { status: 201 });
      }),
      http.post("*/api/v1/pm-plans/:id/generate/", ({ params }) => {
        posted.generate.push(params.id);
        return HttpResponse.json({ id: WO, code: "OT-2026-00300" }, { status: 201 });
      }),
    );
  });

  it("liste les plans avec leur prochaine échéance et génère un OT", async () => {
    const { user } = renderWithRouter("/preventive/plans");
    const table = await screen.findByRole("table", { name: "Plans préventifs" });
    const row = within(table).getByRole("row", { name: /PM-PRS/ });
    expect(row).toHaveTextContent("PR-400");
    expect(row).toHaveTextContent("Tous les 1 mois");
    await user.click(within(row).getByRole("button", { name: "Générer maintenant · PM-PRS" }));
    await waitFor(() => expect(posted.generate).toEqual([PLAN]));
    expect(await screen.findByText(/OT-2026-00300/)).toBeInTheDocument();
  });

  it("crée une gamme avec ses tâches", async () => {
    const { user } = renderWithRouter("/preventive/job-plans");
    await user.click(await screen.findByRole("button", { name: "Nouvelle gamme" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Code"), "GM-CMP");
    await user.type(within(dialog).getByLabelText("Nom"), "Visite compresseur");
    await user.click(within(dialog).getByRole("button", { name: "Ajouter une tâche" }));
    await user.type(within(dialog).getByLabelText("Tâche 1"), "Purger le réservoir");
    await user.type(within(dialog).getByLabelText("Durée de la tâche 1 (h)"), "0,5");
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));
    await waitFor(() => expect(posted.jobPlans).toHaveLength(1));
    expect(posted.jobPlans[0]).toMatchObject({
      code: "GM-CMP",
      name: "Visite compresseur",
      tasks: [{ description: "Purger le réservoir", duration_hours: "0.5" }],
    });
  });

  it("enregistre l'outillage et la priorité d'une tâche (bloc 3.2)", async () => {
    const { user } = renderWithRouter("/preventive/job-plans");
    await user.click(await screen.findByRole("button", { name: "Nouvelle gamme" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Code"), "GM-OUT");
    await user.type(within(dialog).getByLabelText("Nom"), "Serrage");
    await user.click(within(dialog).getByRole("button", { name: "Ajouter une tâche" }));
    await user.type(within(dialog).getByLabelText("Tâche 1"), "Resserrer les colonnes");
    await user.selectOptions(within(dialog).getByLabelText("Outillage de la tâche 1"), PREV);
    await user.selectOptions(within(dialog).getByLabelText("Priorité de la tâche 1"), "2");
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));
    await waitFor(() => expect(posted.jobPlans).toHaveLength(1));
    expect(posted.jobPlans[0]).toMatchObject({
      tasks: [{ description: "Resserrer les colonnes", tool: PREV, priority: 2 }],
    });
  });

  it("échéances en pastilles, tuiles et actions « ⋯ » (bloc 5.1)", async () => {
    const { user } = renderWithRouter("/preventive/plans");
    const table = await screen.findByRole("table", { name: "Plans préventifs" });
    const late = within(table).getByRole("row", { name: /PM-LATE/ });
    expect(within(late).getByText("En retard de 3 j")).toBeInTheDocument();
    const soon = within(table).getByRole("row", { name: /PM-SOON/ });
    expect(within(soon).getByText("Dans 2 j")).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Préventif" })).toBeInTheDocument();
    await user.click(within(late).getByRole("button", { name: "Actions · PM-LATE" }));
    await user.click(await screen.findByRole("menuitem", { name: "Suspendre" }));
    await waitFor(() => expect(posted.suspend).toEqual(["late"]));
    const tile = screen.getByRole("button", { name: /En retard/ });
    await waitFor(() => expect(tile).toHaveTextContent("1"));
    await user.click(tile);
    await waitFor(() =>
      expect(JSON.parse(planQueries.at(-1)!.get("where") ?? "{}")).toEqual({
        op: "and",
        rules: [{ field: "due", operator: "in", value: ["overdue"] }],
      }),
    );
  });

  it("crée un plan calendaire sur une machine", async () => {
    const { user } = renderWithRouter("/preventive/plans");
    await user.click(await screen.findByRole("button", { name: "Nouveau plan" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Code"), "PM-CMP");
    await user.type(within(dialog).getByLabelText("Nom"), "Visite trimestrielle");
    await user.selectOptions(within(dialog).getByLabelText("Gamme"), GAMME);
    await user.selectOptions(await within(dialog).findByLabelText("Machine"), MACHINE);
    await user.selectOptions(await within(dialog).findByLabelText("Type d'OT"), PREV);
    await user.clear(within(dialog).getByLabelText("Tous les"));
    await user.type(within(dialog).getByLabelText("Tous les"), "3");
    await user.selectOptions(within(dialog).getByLabelText("Unité"), "MONTH");
    await user.type(within(dialog).getByLabelText("À partir du"), "2026-12-15");
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));
    await waitFor(() => expect(posted.plans).toHaveLength(1));
    expect(posted.plans[0]).toMatchObject({
      site: SITE_SFX,
      code: "PM-CMP",
      job_plan: GAMME,
      asset: MACHINE,
      wo_type: PREV,
      triggers: [
        {
          trigger_type: "TIME",
          interval_value: 3,
          interval_unit: "MONTH",
          anchor_date: "2026-12-15",
        },
      ],
    });
  });

  it("crée un plan conditionnel déclenché par l'alarme d'un point de mesure (lot 27.2)", async () => {
    const POINT = "0193a1b2-0000-7000-8000-000000000c56";
    const PCOND = "0193a1b2-0000-7000-8000-000000000c57";
    server.use(
      http.get("*/api/v1/lookups/", () =>
        HttpResponse.json(
          page([
            { id: PREV, code: "PREV", label_fr: "Préventif systématique" },
            { id: PCOND, code: "PCOND", label_fr: "Préventif conditionnel" },
          ]),
        ),
      ),
      http.get("*/api/v1/measurement-points/", () =>
        HttpResponse.json(
          page([{ id: POINT, code: "VIB-1", name: "Vibration palier", asset: MACHINE }]),
        ),
      ),
    );
    const { user } = renderWithRouter("/preventive/plans");
    await user.click(await screen.findByRole("button", { name: "Nouveau plan" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Code"), "PM-VIB");
    await user.type(within(dialog).getByLabelText("Nom"), "Contrôle vibratoire");
    await user.selectOptions(within(dialog).getByLabelText("Gamme"), GAMME);
    await user.selectOptions(await within(dialog).findByLabelText("Machine"), MACHINE);
    await user.selectOptions(within(dialog).getByLabelText("Type de déclencheur"), "CONDITION");
    expect(within(dialog).getByLabelText("Type d'OT")).toHaveValue(PCOND);
    expect(within(dialog).queryByLabelText("Tous les")).not.toBeInTheDocument();
    await user.selectOptions(await within(dialog).findByLabelText("Point de mesure"), POINT);
    await user.selectOptions(within(dialog).getByLabelText("Niveau"), "ALARM");
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));
    await waitFor(() => expect(posted.plans).toHaveLength(1));
    expect(posted.plans[0]).toMatchObject({
      wo_type: PCOND,
      triggers: [{ trigger_type: "CONDITION", measurement_point: POINT, condition_level: "ALARM" }],
    });
  });

  it("le technicien consulte sans créer", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(technicianFixture)));
    renderWithRouter("/preventive/job-plans");
    await screen.findByRole("table", { name: "Gammes" });
    expect(screen.queryByRole("button", { name: "Nouvelle gamme" })).toBeNull();
  });
});
