import i18n from "i18next";
import { describe, expect, it } from "vitest";
import "@/lib/i18n";
import type { PlanningEvents } from "./api";
import { buildCalendar, type CalendarInput } from "./calendar-model";
import type { PlanningMatch } from "./fields";

const t = i18n.t.bind(i18n);
const number = new Intl.NumberFormat("fr");
const event = (id: string, extra: object = {}) => ({
  id,
  work_order: `wo-${id}`,
  code: `OT-${id}`,
  title: "Graissage",
  machine: { id: "m1", code: "PR-250", name: "Presse 250 t" },
  employee: "ali",
  start: "2026-12-03T07:00:00Z",
  end: "2026-12-03T09:00:00Z",
  hours: "2.00",
  priority: 3,
  base_state: "PLANNED",
  trade_code: "MEC",
  check_result: "OK",
  to_reassign: false,
  editable: true,
  out_of_week: false,
  due_week_start: null,
  due_week_end: null,
  ...extra,
});
const data = {
  resources: [
    { id: "ali", name: "Ali", team: "a", team_name: "Méca A", trades: [], primary_trade: null },
    { id: "sami", name: "Sami", team: "b", team_name: "Méca B", trades: [], primary_trade: null },
  ],
  assignments: [
    event("1", { out_of_week: true, due_week_start: "2026-11-23", due_week_end: "2026-11-29" }),
    event("2", { employee: "sami" }),
  ],
  absences: [],
  on_call: [],
  holidays: [],
  overloads: [],
  shifts: [],
  loads: [],
} as unknown as PlanningEvents;
const matchOnly1: PlanningMatch = {
  people: new Set(["ali"]),
  assignments: new Set(["1"]),
  backlog: new Set(),
  active: true,
};
const base: CalendarInput = {
  data,
  match: matchOnly1,
  mode: "hide",
  detail: "people",
  expanded: new Set(),
  dragging: null,
  viewType: "resourceTimelineWeek",
  t,
  number,
};

describe("modèle du Gantt (bloc 6.4)", () => {
  it("masqués : personnes et OT hors filtre retirés", () => {
    const { events, resources } = buildCalendar(base);
    expect(events.map((row) => row.id)).toContain("1");
    expect(events.map((row) => row.id)).not.toContain("2");
    expect(resources.map((row) => row.id)).toEqual(["team:a", "ali"]);
  });

  it("grisés : OT hors filtre présents, atténués et figés", () => {
    const { events } = buildCalendar({ ...base, mode: "dim" });
    const dimmed = events.find((row) => row.id === "2");
    expect(dimmed?.editable).toBe(false);
    expect(dimmed?.classNames).toContain("opacity-35");
  });

  it("⚠ et contour rouge pour un préventif hors de sa semaine", () => {
    const placed = buildCalendar(base).events.find((row) => row.id === "1");
    expect(String(placed?.title).startsWith("⚠ ")).toBe(true);
    expect(placed?.classNames).toContain("planning-out-of-week");
    expect(placed?.extendedProps?.dueWeek).toEqual({ start: "2026-11-23", end: "2026-11-29" });
  });

  it("liseré de priorité sur fond transparent, contenu prêt pour la carte (refonte 2)", () => {
    const placed = buildCalendar(base).events.find((row) => row.id === "1");
    expect(placed?.backgroundColor).toBe("transparent");
    expect(placed?.borderColor).toBe("transparent");
    expect(placed?.extendedProps).toMatchObject({
      kind: "assignment",
      code: "OT-1",
      title: "Graissage",
      machineCode: "PR-250",
      outOfWeek: true,
      look: { stripe: "#d97706", reassign: false, overridden: false },
    });
  });

  it("jauge de charge par équipe et par jour (refonte 2)", () => {
    const { events } = buildCalendar({
      ...base,
      data: {
        ...data,
        loads: [{ employee: "ali", day: "2026-12-03", load: "12.00", capacity: "48.00" }],
      } as unknown as PlanningEvents,
    });
    const gauge = events.find((row) => row.id === "team-load-a-2026-12-03");
    expect(gauge?.backgroundColor).toBe("transparent");
    // Calée sur la plage affichée (5 h – 23 h sans poste) : FullCalendar ne la coupe pas.
    expect(gauge).toMatchObject({ start: "2026-12-03T05:00:00", end: "2026-12-03T23:00:00" });
    expect(gauge?.allDay).toBeFalsy();
    expect(gauge?.extendedProps).toMatchObject({
      kind: "team-load",
      load: { percent: 25, level: "low" },
      label: "12 h / 48 h",
    });
  });

  it("semaine d'échéance hachurée pendant le déplacement", () => {
    const { events } = buildCalendar({
      ...base,
      dragging: { start: "2026-11-23", end: "2026-11-29" },
    });
    expect(events.find((row) => row.id === "due-week")).toMatchObject({
      start: "2026-11-23",
      end: "2026-11-30",
      display: "background",
      classNames: ["planning-due-week"],
    });
  });

  it("mode Équipes : seules les équipes dépliées montrent leurs personnes", () => {
    const all: PlanningMatch = {
      people: new Set(["ali", "sami"]),
      assignments: new Set(["1", "2"]),
      backlog: new Set(),
      active: false,
    };
    const { resources } = buildCalendar({
      ...base,
      match: all,
      detail: "teams",
      expanded: new Set(["team:b"]),
    });
    expect(resources.map((row) => row.id)).toEqual(["team:a", "team:b", "sami"]);
    expect(resources.find((row) => row.id === "team:a")?.count).toBe(1);
  });
});
