import i18n from "i18next";
import { describe, expect, it } from "vitest";
import "@/lib/i18n";
import type { BacklogRow, PlanningEvent, PlanningEvents } from "./api";
import {
  applyPlanningFilter,
  fieldCounts,
  planningFields,
  planningPresets,
  personStats,
} from "./fields";
import { synthesis } from "./synthesis";

const t = i18n.t.bind(i18n);
const TEAM_A = "team-a";
const TEAM_B = "team-b";

function work(extra: Partial<PlanningEvent> = {}): PlanningEvent {
  return {
    id: "as-1",
    work_order: "wo-1",
    code: "OT-1",
    title: "Graissage",
    employee: "ali",
    start: "2026-11-23T07:00:00Z",
    end: "2026-11-23T09:00:00Z",
    hours: "2.00",
    priority: 3,
    base_state: "PLANNED",
    trade_code: "MEC",
    check_result: "OK",
    to_reassign: false,
    editable: true,
    wo_type: "type-prev",
    wo_type_label: "Préventif",
    wo_category: "PREVENTIVE_TIME",
    team: TEAM_A,
    team_name: "Méca A",
    pm_due_date: "2026-11-24",
    due_week_start: "2026-11-23",
    due_week_end: "2026-11-29",
    out_of_week: false,
    overdue: false,
    asset_criticality: "A",
    asset_class: null,
    machine: { id: "m-p3", code: "P3", name: "Presse 250 t" },
    locations: [
      { id: "z0", name: "Usine" },
      { id: "z1", name: "Atelier presses" },
    ],
    ...extra,
  } as PlanningEvent;
}

function backlogRow(extra: Partial<BacklogRow> = {}): BacklogRow {
  return {
    ...(work() as unknown as BacklogRow),
    id: "bk-1",
    code: "OT-9",
    title: "Fuite",
    priority: 1,
    wo_category: "CORRECTIVE",
    team: TEAM_B,
    team_name: "Méca B",
    site: "s",
    due_date: null,
    base_state: "APPROVED",
    hours_to_plan: "3.00",
    trades: [{ trade: "mec", code: "MEC", name: "Mécanique", hours: "3.00" }],
    assignment: null,
    out_of_week: false,
    ...extra,
  } as BacklogRow;
}

const data = {
  resources: [
    {
      id: "ali",
      name: "Ali",
      team: TEAM_A,
      team_name: "Méca A",
      trades: [{ id: "mec", code: "MEC" }],
      primary_trade: "mec",
    },
    {
      id: "sami",
      name: "Sami",
      team: TEAM_B,
      team_name: "Méca B",
      trades: [{ id: "ele", code: "ELE" }],
      primary_trade: "ele",
    },
  ],
  assignments: [
    work({ hours: "7.50", end: "2026-11-23T14:30:00Z" }),
    work({
      id: "as-2",
      work_order: "wo-2",
      employee: "sami",
      wo_category: "CORRECTIVE",
      team: TEAM_B,
      trade_code: "ELE",
      hours: "2.00",
    }),
  ],
  absences: [],
  on_call: [],
  holidays: [],
  overloads: [],
  shifts: [
    { employee: "ali", start: "2026-11-23T05:00:00Z", end: "2026-11-23T13:00:00Z", code: "M" },
    { employee: "sami", start: "2026-11-23T05:00:00Z", end: "2026-11-23T13:00:00Z", code: "M" },
  ],
  loads: [
    { employee: "ali", day: "2026-11-23", load: "7.50", capacity: "8.00" },
    { employee: "sami", day: "2026-11-23", load: "2.00", capacity: "8.00" },
    { employee: "ali", day: "2026-11-24", load: "0.00", capacity: "8.00" },
    { employee: "sami", day: "2026-11-24", load: "0.00", capacity: "8.00" },
  ],
} as unknown as PlanningEvents;
const backlog = [backlogRow()];
const fields = planningFields(t);
const tree = (...rules: object[]) => ({ op: "and" as const, rules: rules as never[] });

describe("filtre du Planning (bloc 6.4)", () => {
  it("le type préventif ne garde que les personnes qui en ont un", () => {
    const match = applyPlanningFilter(
      tree({ field: "wo_category", operator: "in", value: ["PREVENTIVE_TIME"] }),
      data,
      backlog,
      fields,
    );
    expect([...match.people]).toEqual(["ali"]);
    expect([...match.assignments]).toEqual(["as-1"]);
    expect(match.backlog.size).toBe(0);
  });

  it("une règle de personne réduit les lignes, pas le backlog", () => {
    const match = applyPlanningFilter(
      tree({ field: "team", operator: "in", value: [TEAM_A] }),
      data,
      backlog,
      fields,
    );
    expect([...match.people]).toEqual(["ali"]);
    expect([...match.backlog]).toEqual(["bk-1"]);
  });

  it("l'équipe de l'OT réduit le backlog ; arbre vide = tout", () => {
    const byTeam = applyPlanningFilter(
      tree({ field: "wo_team", operator: "in", value: [TEAM_A] }),
      data,
      backlog,
      fields,
    );
    expect(byTeam.backlog.size).toBe(0);
    const all = applyPlanningFilter(tree(), data, backlog, fields);
    expect(all.people.size).toBe(2);
    expect(all.active).toBe(false);
  });

  it("personnes libres : pic de charge ≤ 60 %", () => {
    expect(personStats(data).get("ali")?.peakPct).toBe(94);
    const match = applyPlanningFilter(
      tree({ field: "peak_load_pct", operator: "lte", value: 60 }),
      data,
      backlog,
      fields,
    );
    expect([...match.people]).toEqual(["sami"]);
  });

  it("compteurs des pastilles et filtres rapides", () => {
    expect(fieldCounts("wo_category", data, backlog).get("CORRECTIVE")).toBe(2);
    expect(fieldCounts("team", data, backlog).get(TEAM_A)).toBe(1);
    const presets = planningPresets(t, [TEAM_A], { from: "2026-11-23", to: "2026-11-29" });
    expect(presets).toHaveLength(6);
    expect(presets.find((row) => row.id === "out-of-week")?.tree.rules).toEqual([
      { field: "out_of_week", operator: "is_true", value: undefined },
    ]);
    expect(planningPresets(t, [], null)).toHaveLength(5);
  });
});

describe("synthèse de la charge (bloc 6.4)", () => {
  it("alerte rouge au-delà de 75 %, jour le plus libre, backlog qui tient", () => {
    const match = applyPlanningFilter(tree(), data, backlog, fields);
    const result = synthesis(data, backlog, match, "Sans équipe");
    expect(result.kpis.load).toBe(9.5);
    expect(result.kpis.capacity).toBe(32);
    expect(result.kpis.loadPct).toBe(30);
    expect(result.kpis.backlogHours).toBe(3);
    const red = result.alerts.find((alert) => alert.level === "red");
    expect(red).toMatchObject({ key: "teamDay", teamName: "Méca A", pct: 94, trade: "MEC" });
    expect(result.alerts.find((alert) => alert.key === "freest")).toMatchObject({
      day: "2026-11-24",
      free: 16,
    });
    expect(result.alerts.find((alert) => alert.key === "backlogFits")).toBeTruthy();
    expect(result.byTrade[0]).toMatchObject({ code: "MEC", pct: 47 });
    expect(result.byTeam.map((row) => row.name)).toEqual(["Méca A", "Méca B"]);
  });

  it("sans données : chiffres à 0 et rien à signaler", () => {
    const empty = {
      ...data,
      resources: [],
      assignments: [],
      loads: [],
      shifts: [],
    } as PlanningEvents;
    const match = applyPlanningFilter(tree(), empty, [], fields);
    const result = synthesis(empty, [], match, "Sans équipe");
    expect(result.kpis.loadPct).toBe(0);
    expect(result.alerts).toEqual([{ level: "info", key: "nothing" }]);
  });
});
