/** Modèle du Gantt (blocs 6.1 et 6.4) : ressources (équipes, personnes) et événements, selon le
 *  filtre (masqué ou grisé), le niveau de détail et le préventif en cours de déplacement. */
import type { EventInput } from "@fullcalendar/core";
import type { TFunction } from "i18next";
import type { PlanningEvents } from "./api";
import type { PlanningMatch } from "./fields";
import { assignmentLook, teamDays, teamLoad, timeWindow } from "./gantt";

export type Detail = "teams" | "people";
export type DisplayMode = "hide" | "dim";
export type DueWeek = { start: string; end: string };

export const teamKey = (team: string | null) => `team:${team ?? "none"}`;

export function nextDay(day: string): string {
  const [year, month, date] = day.split("-").map(Number);
  const next = new Date(Date.UTC(year, month - 1, date + 1));
  return next.toISOString().slice(0, 10);
}

export type CalendarInput = {
  data: PlanningEvents | undefined;
  match: PlanningMatch;
  mode: DisplayMode;
  detail: Detail;
  expanded: Set<string>;
  dragging: DueWeek | null;
  viewType: string;
  t: TFunction;
  number: Intl.NumberFormat;
};

export function buildCalendar({
  data,
  match,
  mode,
  detail,
  expanded,
  dragging,
  viewType,
  t,
  number,
}: CalendarInput): {
  events: EventInput[];
  resources: { id: string; title: string; parentId?: string; kind: string; count?: number }[];
  hours: { slotMinTime: string; slotMaxTime: string };
} {
  const all = data?.resources ?? [];
  const people = mode === "hide" ? all.filter((row) => match.people.has(row.id)) : all;
  const teams = new Map<string, { title: string; count: number }>();
  for (const row of people) {
    const key = teamKey(row.team);
    const team = teams.get(key) ?? { title: row.team_name || t("planning.noTeam"), count: 0 };
    team.count += 1;
    teams.set(key, team);
  }
  const shownPeople = people.filter(
    (row) => detail === "people" || expanded.has(teamKey(row.team)),
  );
  const ids = new Set(shownPeople.map((row) => row.id));
  const names = new Map(all.map((row) => [row.id, row.name]));
  const onPerson = <T extends { employee: string | null }>(row: T) =>
    row.employee !== null && ids.has(row.employee);
  const timeline = viewType.startsWith("resourceTimeline");
  const shifts = (data?.shifts ?? []).filter(onPerson);
  const visibleTeams = new Set(teams.keys());
  // Plage horaire : postes de toutes les personnes visibles, même dans une équipe repliée.
  const visible = new Set(people.map((row) => row.id));
  const hours = timeWindow((data?.shifts ?? []).filter((row) => visible.has(row.employee)));
  // Refonte 2 : la jauge d'un jour couvre la plage affichée, pas 0 h – 24 h (sinon coupée).
  const windowOf = (day: string) => ({
    start: `${day}T${hours.slotMinTime}`,
    end:
      hours.slotMaxTime >= "24:00:00" ? `${nextDay(day)}T00:00:00` : `${day}T${hours.slotMaxTime}`,
  });
  const summaries = [...teamDays(people, data?.loads ?? [])]
    .filter(([team]) => visibleTeams.has(`team:${team}`))
    .flatMap(([team, days]) =>
      [...days]
        .filter(([, value]) => value.load > 0 || value.capacity > 0)
        .map(([day, value]) => ({
          id: `team-load-${team}-${day}`,
          resourceId: `team:${team}`,
          ...windowOf(day),
          editable: false,
          title: t("planning.teamLoad", {
            load: number.format(value.load),
            capacity: number.format(value.capacity),
          }),
          // Refonte 2 : jauge dessinée par le contenu de l'événement, pas un aplat coloré.
          backgroundColor: "transparent",
          borderColor: "transparent",
          extendedProps: {
            kind: "team-load",
            load: teamLoad(value.load, value.capacity),
            label: t("planning.teamLoad", {
              load: number.format(value.load),
              capacity: number.format(value.capacity),
            }),
          },
        })),
    );
  const assignments = (data?.assignments ?? [])
    .filter(onPerson)
    .filter((event) => mode === "dim" || match.assignments.has(event.id));
  const events: EventInput[] = [
    ...assignments.map((event) => {
      const matched = match.assignments.has(event.id);
      const classNames = [
        ...(event.out_of_week ? ["planning-out-of-week"] : []),
        ...(matched ? [] : ["opacity-35"]),
      ];
      return {
        id: event.id,
        resourceId: event.employee ?? undefined,
        start: event.start ?? undefined,
        end: event.end ?? undefined,
        title: `${event.out_of_week ? t("planning.outOfWeekMark") : ""}${event.code} · ${event.title}`,
        // Refonte 2 : carte claire à liseré de priorité, dessinée par le contenu de l'événement.
        backgroundColor: "transparent",
        borderColor: "transparent",
        editable: event.editable && matched,
        classNames,
        extendedProps: {
          workOrder: event.work_order,
          kind: "assignment",
          look: assignmentLook(event),
          code: event.code,
          title: event.title,
          machineCode: event.machine?.code ?? null,
          outOfWeek: event.out_of_week,
          dueWeek:
            event.due_week_start && event.due_week_end
              ? { start: event.due_week_start, end: event.due_week_end }
              : null,
        },
      };
    }),
    ...(dragging
      ? [
          {
            id: "due-week",
            start: dragging.start,
            end: nextDay(dragging.end),
            allDay: true,
            display: "background",
            classNames: ["planning-due-week"],
          },
        ]
      : []),
    ...(timeline
      ? shifts.map((row) => ({
          id: `shift-${row.employee}-${row.start}`,
          resourceId: row.employee,
          start: row.start,
          end: row.end,
          display: "background",
          color: "#bbf7d0",
          title: t("planning.shift", { code: row.code }),
        }))
      : []),
    ...(timeline ? summaries : []),
    ...(data?.absences ?? []).filter(onPerson).map((row) => ({
      id: `absence-${row.id}`,
      resourceId: row.employee,
      start: row.start,
      end: row.end,
      display: "background",
      color: "#9ca3af",
      classNames: ["gantt-absence"],
      title: t(`planning.absenceTypes.${row.absence_type}`, row.absence_type),
    })),
    ...(data?.on_call ?? []).filter(onPerson).map((row) => ({
      id: `oncall-${row.id}`,
      resourceId: row.employee,
      start: row.start,
      end: row.end,
      display: "background",
      color: "#bae6fd",
      title: t("planning.onCall"),
    })),
    ...(data?.holidays ?? []).map((row) => ({
      id: `holiday-${row.day}`,
      start: row.day,
      end: nextDay(row.day),
      allDay: true,
      display: "background",
      color: "#fde68a",
      title: row.name,
    })),
    ...(data?.overloads ?? []).filter(onPerson).map((row) => ({
      id: `overload-${row.employee}-${row.day}`,
      resourceId: row.employee,
      start: row.day,
      end: nextDay(row.day),
      allDay: true,
      display: "background",
      color: "#fecaca",
      title: t("planning.overloadOf", { name: names.get(row.employee) ?? "" }),
    })),
  ];
  const resources = [
    ...[...teams].map(([id, team]) => ({ id, title: team.title, kind: "team", count: team.count })),
    ...shownPeople.map((row) => ({
      id: row.id,
      title: row.name,
      parentId: teamKey(row.team),
      kind: "person",
    })),
  ];
  return { events, resources, hours };
}
