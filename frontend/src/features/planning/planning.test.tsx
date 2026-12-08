import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const WO = "0193a1b2-0000-7000-8000-000000000b01";
const WO_LATE = "0193a1b2-0000-7000-8000-000000000b02";
const AMINE = "0193a1b2-0000-7000-8000-000000000b03";
const HICHEM = "0193a1b2-0000-7000-8000-000000000b04";
const MEC = "0193a1b2-0000-7000-8000-000000000b05";
const ASSIGNMENT = "0193a1b2-0000-7000-8000-000000000b06";
const TEAM_MEC = "0193a1b2-0000-7000-8000-000000000b07";

/** Jours du `from` au `to` inclus (dates locales AAAA-MM-JJ). */
function daysOf(from: string, to: string): string[] {
  const days: string[] = [];
  const cursor = new Date(`${from}T12:00`);
  const last = new Date(`${to}T12:00`);
  while (cursor <= last) {
    const pad = (value: number) => String(value).padStart(2, "0");
    days.push(`${cursor.getFullYear()}-${pad(cursor.getMonth() + 1)}-${pad(cursor.getDate())}`);
    cursor.setDate(cursor.getDate() + 1);
  }
  return days;
}

const weekday = (day: string) => [1, 2, 3, 4, 5].includes(new Date(`${day}T12:00`).getDay());

const woFields = {
  wo_type: null,
  wo_category: "CORRECTIVE",
  pm_due_date: null,
  due_week_start: null,
  due_week_end: null,
  out_of_week: false,
  overdue: false,
  asset_criticality: "",
  asset_class: null,
  machine: { id: "0193a1b2-0000-7000-8000-000000000b08", code: "PR-400", name: "Presse" },
  locations: [{ id: "0193a1b2-0000-7000-8000-000000000b09", name: "Atelier presses" }],
};

const backlog = [
  {
    ...woFields,
    id: WO,
    code: "OT-2026-00151",
    title: "Fuite vérin coussin",
    priority: 1,
    wo_type_label: "Correctif",
    asset_code: "PR-400",
    site: SITE_SFX,
    team: null,
    team_name: "",
    due_date: "2026-11-25T16:00:00Z",
    base_state: "APPROVED",
    hours_to_plan: "3.00",
    trades: [{ trade: MEC, code: "MEC", name: "Mécanique", hours: "3.00" }],
    assignment: null,
  },
];

const event = {
  ...woFields,
  team: TEAM_MEC,
  team_name: "Mécanique",
  wo_type_label: "Correctif",
  id: ASSIGNMENT,
  work_order: WO_LATE,
  code: "OT-2026-00140",
  title: "Graissage convoyeur",
  employee: AMINE,
  start: "2026-11-23T08:00:00Z",
  end: "2026-11-23T10:00:00Z",
  hours: "2.00",
  priority: 3,
  base_state: "PLANNED",
  trade_code: "MEC",
  check_result: "OK",
  to_reassign: true,
  editable: true,
};

const candidates = [
  {
    employee: AMINE,
    name: "Amine Mansour",
    team_name: "Mécanique",
    ok: true,
    issues: [],
    load_hours: "18.00",
    capacity_hours: "40.00",
  },
  {
    employee: HICHEM,
    name: "Hichem Jlassi",
    team_name: "Mécanique",
    ok: false,
    issues: [{ kind: "CERTIFICATION", message: "Hichem Jlassi : habilitation B1V absente" }],
    load_hours: "31.00",
    capacity_hours: "40.00",
  },
];

describe("planning", () => {
  let posted: Record<string, unknown>[];

  beforeEach(() => {
    posted = [];
    tokenStore.set("token");
    setCurrentSite(SITE_SFX);
    window.history.replaceState(null, "", "/");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/teams/", () =>
        HttpResponse.json(page([{ id: TEAM_MEC, code: "MEC", name: "Mécanique" }])),
      ),
      http.get("*/api/v1/planning/backlog/", () => HttpResponse.json(backlog)),
      http.get("*/api/v1/planning/to-reassign/", () =>
        HttpResponse.json([{ ...event, employee_name: "Amine Mansour", reason: "Congé du 23/11" }]),
      ),
      http.get("*/api/v1/teams/:id/", () => HttpResponse.json({ id: TEAM_MEC, name: "Mécanique" })),
      http.get("*/api/v1/planning/events/", ({ request }) => {
        const query = new URL(request.url).searchParams;
        const days = daysOf(query.get("from") ?? "", query.get("to") ?? "");
        return HttpResponse.json({
          resources: [
            {
              id: AMINE,
              name: "Amine Mansour",
              team: TEAM_MEC,
              team_name: "Mécanique",
              trades: [{ id: MEC, code: "MEC" }],
              primary_trade: MEC,
            },
            {
              id: HICHEM,
              name: "Hichem Jlassi",
              team: TEAM_MEC,
              team_name: "Mécanique",
              trades: [{ id: MEC, code: "MEC" }],
              primary_trade: MEC,
            },
          ],
          assignments: [event],
          absences: [],
          on_call: [],
          holidays: [],
          overloads: [],
          shifts: days.filter(weekday).map((day) => ({
            employee: AMINE,
            start: new Date(`${day}T07:00`).toISOString(),
            end: new Date(`${day}T15:00`).toISOString(),
            code: "J",
          })),
          loads: days.flatMap((day, index) =>
            [AMINE, HICHEM].map((employee) => ({
              employee,
              day,
              load: employee === AMINE && index === 0 ? "2.00" : "0.00",
              capacity: employee === AMINE && weekday(day) ? "8.00" : "0.00",
            })),
          ),
        });
      }),
      http.get("*/api/v1/planning/load-capacity/", () =>
        HttpResponse.json({
          weeks: ["2026-11-23"],
          rows: [
            {
              week: "2026-11-23",
              trade: MEC,
              code: "MEC",
              name: "Mécanique",
              load: "92.00",
              capacity: "80.00",
            },
          ],
          backlog: [{ trade: MEC, code: "MEC", name: "Mécanique", hours: "3.00" }],
        }),
      ),
      http.get("*/api/v1/planning/candidates/", () => HttpResponse.json(candidates)),
      http.post("*/api/v1/planning/assignments/", async ({ request }) => {
        posted.push((await request.json()) as Record<string, unknown>);
        return HttpResponse.json(
          { assignment: { ...event, work_order: WO, code: "OT-2026-00151" }, warnings: [] },
          { status: 201 },
        );
      }),
    );
  });

  it("liste le backlog et les affectations à réaffecter", async () => {
    renderWithRouter("/planning");
    const panel = await screen.findByRole("region", { name: /Backlog/ });
    const item = await within(panel).findByRole("listitem", { name: /OT-2026-00151/ });
    expect(item).toHaveTextContent("MEC 3 h");
    expect(item).toHaveTextContent("P1");
    const reassign = screen.getByRole("region", { name: /À réaffecter/ });
    expect(within(reassign).getByText(/Congé du 23\/11/)).toBeInTheDocument();
  });

  it("propose les candidats et affecte celui qui remplit tout", async () => {
    const { user } = renderWithRouter("/planning");
    await user.click(await screen.findByRole("button", { name: "Candidats · OT-2026-00151" }));
    const dialog = await screen.findByRole("dialog");
    await user.clear(within(dialog).getByLabelText("Jour"));
    await user.type(within(dialog).getByLabelText("Jour"), "2026-11-24");
    await user.clear(within(dialog).getByLabelText("Début"));
    await user.type(within(dialog).getByLabelText("Début"), "08:00");
    const amine = await within(dialog).findByRole("listitem", { name: /Amine Mansour/ });
    expect(amine).toHaveTextContent("18 h / 40 h");
    await user.click(within(amine).getByRole("button", { name: "Affecter · Amine Mansour" }));
    await waitFor(() => expect(posted).toHaveLength(1));
    expect(posted[0]).toEqual({
      work_order: WO,
      employee: AMINE,
      start: new Date("2026-11-24T08:00").toISOString(),
      end: new Date("2026-11-24T11:00").toISOString(),
    });
  });

  it("force une affectation avec un motif", async () => {
    const { user } = renderWithRouter("/planning");
    await user.click(await screen.findByRole("button", { name: "Candidats · OT-2026-00151" }));
    const dialog = await screen.findByRole("dialog");
    const hichem = await within(dialog).findByRole("listitem", { name: /Hichem Jlassi/ });
    expect(hichem).toHaveTextContent("habilitation B1V absente");
    await user.click(within(hichem).getByRole("button", { name: "Forcer · Hichem Jlassi" }));
    const override = await screen.findByRole("dialog", { name: /Exigences non remplies/ });
    await user.type(within(override).getByLabelText("Motif du forçage"), "Accompagné");
    await user.click(within(override).getByRole("button", { name: "Forcer l'affectation" }));
    await waitFor(() => expect(posted).toHaveLength(1));
    expect(posted[0]).toMatchObject({ employee: HICHEM, override_reason: "Accompagné" });
  });

  it("n'affecte pas un externe sans accueil sécurité (règle 14, lot 23.1)", async () => {
    server.use(
      http.get("*/api/v1/planning/candidates/", () =>
        HttpResponse.json([
          {
            employee: "0193a1b2-0000-7000-8000-000000000a77",
            name: "Chokri Mabrouk",
            team_name: "",
            ok: false,
            issues: [
              {
                kind: "INDUCTION",
                message: "Chokri Mabrouk : intervenant externe sans accueil sécurité valide",
              },
            ],
            load_hours: "0.00",
            capacity_hours: "40.00",
          },
        ]),
      ),
    );
    const { user } = renderWithRouter("/planning");
    await user.click(await screen.findByRole("button", { name: "Candidats · OT-2026-00151" }));
    const dialog = await screen.findByRole("dialog");
    const chokri = await within(dialog).findByRole("listitem", { name: /Chokri Mabrouk/ });
    expect(chokri).toHaveTextContent("Non affectable (règle 14");
    expect(within(chokri).queryByRole("button")).toBeNull();
  });

  it("compare charge et capacité par métier sur 4 semaines (onglet Charge)", async () => {
    const { user } = renderWithRouter("/planning");
    await user.click(await screen.findByRole("tab", { name: "Charge et capacité" }));
    const trend = await screen.findByRole("article", { name: "MEC Mécanique" });
    expect(trend).toHaveTextContent("92 h / 80 h");
    expect(within(trend).getByText("Dépassement")).toBeInTheDocument();
  });

  it("affiche les équipes, puis les personnes au choix « Personnes »", async () => {
    const { user } = renderWithRouter("/planning");
    expect(await findInCalendar("Mécanique")).toBeInTheDocument();
    expect(within(calendar()).queryByText("Hichem Jlassi")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Tout replier" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Personnes" }));
    expect(await within(calendar()).findByText("Hichem Jlassi")).toBeInTheDocument();
  });

  it("déplie une seule équipe d'un clic sur sa ligne", async () => {
    const { user } = renderWithRouter("/planning");
    await user.click(await screen.findByRole("button", { name: "Déplier ou replier Mécanique" }));
    expect(await within(calendar()).findByText("Amine Mansour")).toBeInTheDocument();
  });

  it("cale la plage horaire du Gantt sur les postes (bloc 6.1)", async () => {
    renderWithRouter("/planning");
    await waitFor(() => expect(screen.queryAllByText("05 h")).toHaveLength(0));
    expect(screen.getAllByText("07 h").length).toBeGreaterThan(0);
  });

  it("montre la charge de chaque personne par jour (onglet Charge)", async () => {
    const { user } = renderWithRouter("/planning");
    await user.click(await screen.findByRole("tab", { name: "Charge et capacité" }));
    const table = await screen.findByRole("table", { name: "Charge par personne" });
    const amine = await within(table).findByRole("row", { name: /Amine Mansour/ });
    const cells = within(amine).getAllByRole("cell");
    expect(cells[1]).toHaveTextContent("2 h / 8 h");
    expect(cells[1]).toHaveAttribute("data-level", "low");
    expect(cells[6]).toHaveTextContent("—");
    expect(cells[8]).toHaveTextContent("2 h / 40 h");
    await user.click(within(table).getByRole("button", { name: "Mécanique" }));
    expect(within(table).queryByRole("row", { name: /Amine Mansour/ })).not.toBeInTheDocument();
  });

  it("filtre sur une personne avec la pastille « Personne » (bloc 6.4)", async () => {
    // L'onglet est lu dans l'adresse du navigateur (`?tab=load`).
    window.history.replaceState(null, "", "/planning?tab=load");
    const { user } = renderWithRouter("/planning");
    const table = await screen.findByRole("table", { name: "Charge par personne" });
    await within(table).findByRole("row", { name: /Amine Mansour/ });
    await user.click(screen.getByRole("button", { name: "Personne" }));
    await user.click(await screen.findByLabelText(/Hichem Jlassi/));
    await user.click(screen.getByRole("button", { name: "Confirmer" }));
    await waitFor(() =>
      expect(within(table).queryByRole("row", { name: /Amine Mansour/ })).not.toBeInTheDocument(),
    );
    expect(within(table).getByRole("row", { name: /Hichem Jlassi/ })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("1 personnes");
  });

  it("onglet Backlog : tableau filtré par « Urgences P1 »", async () => {
    const { user } = renderWithRouter("/planning");
    await user.click(await screen.findByRole("tab", { name: /Backlog/ }));
    const table = await screen.findByRole("table", { name: /Backlog/ });
    expect(await within(table).findByText("OT-2026-00151")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Préventifs de la période" }));
    expect(
      await within(table).findByText("Aucun OT à planifier pour ce filtre."),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Urgences P1" }));
    expect(await within(table).findByText("OT-2026-00151")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Backlog (1)" })).toBeInTheDocument();
  });

  it("onglet Charge : chiffres clés et phrase du backlog", async () => {
    const { user } = renderWithRouter("/planning");
    await user.click(await screen.findByRole("tab", { name: "Charge et capacité" }));
    expect(await screen.findByText("Charge de la période")).toBeInTheDocument();
    expect(
      screen.getByText(/h à planifier, .* h libres sur la période : tout peut être placé/),
    ).toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Synthèse par équipe" })).toBeInTheDocument();
  });
});

async function findInCalendar(text: string): Promise<HTMLElement> {
  await waitFor(() => calendar());
  return within(calendar()).findByText(text);
}

function calendar(): HTMLElement {
  const element = document.querySelector<HTMLElement>(".planning-calendar");
  if (!element) throw new Error("Gantt absent");
  return element;
}
