/** Synthèses de l'onglet « Charge et capacité » (bloc 6.4, E63) : chiffres clés, courbe par
 *  jour, charge par métier et par équipe, phrases d'alerte. Fonctions pures. */
import type { BacklogRow, PlanningEvents } from "./api";
import type { PlanningMatch } from "./fields";

/** Seuil rouge de l'utilisateur : au-delà de 75 %. */
const RED = 0.75;

export type DayLoad = { day: string; load: number; capacity: number; over: number };
export type TradeLoad = { code: string; load: number; capacity: number; pct: number };
export type TeamLoad = { team: string; name: string; days: DayLoad[] };
export type Alert =
  | {
      level: "red";
      key: "teamDay";
      day: string;
      team: string;
      teamName: string;
      pct: number;
      trade: string;
      tradeLoad: number;
      tradeCapacity: number;
    }
  | { level: "info"; key: "freest"; day: string; free: number }
  | {
      level: "info" | "orange";
      key: "backlogFits" | "backlogGap";
      backlog: number;
      free: number;
      gap: number;
    }
  | { level: "info"; key: "nothing" };

export type Synthesis = {
  kpis: {
    load: number;
    capacity: number;
    loadPct: number;
    tightestTrade: TradeLoad | null;
    freestDay: { day: string; free: number } | null;
    backlogHours: number;
    overloadedPeople: number;
    outOfWeek: number;
  };
  byDay: DayLoad[];
  byTrade: TradeLoad[];
  byTeam: TeamLoad[];
  alerts: Alert[];
};

const round = (value: number) => Math.round(value * 10) / 10;
const pct = (load: number, capacity: number) =>
  capacity > 0 ? Math.round((load / capacity) * 100) : load > 0 ? 999 : 0;

function localDay(value: string): string {
  const date = new Date(value);
  const pad = (number: number) => String(number).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

export function synthesis(
  data: PlanningEvents | undefined,
  backlog: BacklogRow[],
  match: PlanningMatch,
  noTeam: string,
): Synthesis {
  const people = (data?.resources ?? []).filter((row) => match.people.has(row.id));
  const visible = new Set(people.map((row) => row.id));
  const assignments = (data?.assignments ?? []).filter(
    (row) => match.assignments.has(row.id) && row.employee && visible.has(row.employee),
  );
  const loads = (data?.loads ?? []).filter((row) => visible.has(row.employee));
  const teamOf = new Map(people.map((row) => [row.id, row.team ?? ""]));
  const teamName = new Map(people.map((row) => [row.team ?? "", row.team_name || noTeam]));
  const tradeCode = new Map<string, string>();
  for (const person of people)
    for (const trade of person.trades ?? []) tradeCode.set(trade.id, trade.code);
  const primaryCode = new Map(
    people.map((row) => [
      row.id,
      row.primary_trade ? (tradeCode.get(row.primary_trade) ?? "") : "",
    ]),
  );

  // Par jour (et par équipe et jour).
  const days = new Map<string, DayLoad>();
  const teamDays = new Map<string, Map<string, DayLoad>>();
  for (const row of loads) {
    const load = Number(row.load);
    const capacity = Number(row.capacity);
    const day = days.get(row.day) ?? { day: row.day, load: 0, capacity: 0, over: 0 };
    day.load += load;
    day.capacity += capacity;
    days.set(row.day, day);
    const team = teamOf.get(row.employee) ?? "";
    const byDay = teamDays.get(team) ?? new Map<string, DayLoad>();
    const entry = byDay.get(row.day) ?? { day: row.day, load: 0, capacity: 0, over: 0 };
    entry.load += load;
    entry.capacity += capacity;
    byDay.set(row.day, entry);
    teamDays.set(team, byDay);
  }
  const byDay = [...days.values()]
    .sort((a, b) => a.day.localeCompare(b.day))
    .map((row) => ({
      ...row,
      load: round(row.load),
      capacity: round(row.capacity),
      over: round(Math.max(0, row.load - row.capacity)),
    }));

  // Par métier : charge = heures des affectations ; capacité = postes des personnes dont c'est
  // le métier principal.
  const trades = new Map<string, { load: number; capacity: number }>();
  for (const row of assignments) {
    const entry = trades.get(row.trade_code) ?? { load: 0, capacity: 0 };
    entry.load += Number(row.hours);
    trades.set(row.trade_code, entry);
  }
  for (const row of loads) {
    const code = primaryCode.get(row.employee);
    if (!code) continue;
    const entry = trades.get(code) ?? { load: 0, capacity: 0 };
    entry.capacity += Number(row.capacity);
    trades.set(code, entry);
  }
  const byTrade = [...trades]
    .filter(([code]) => code)
    .map(([code, value]) => ({
      code,
      load: round(value.load),
      capacity: round(value.capacity),
      pct: pct(value.load, value.capacity),
    }))
    .sort((a, b) => b.pct - a.pct || a.code.localeCompare(b.code));

  const byTeam = [...teamDays]
    .map(([team, map]) => ({
      team,
      name: teamName.get(team) ?? noTeam,
      days: [...map.values()]
        .sort((a, b) => a.day.localeCompare(b.day))
        .map((row) => ({ ...row, load: round(row.load), capacity: round(row.capacity) })),
    }))
    .sort((a, b) => a.name.localeCompare(b.name));

  const load = round(byDay.reduce((sum, row) => sum + row.load, 0));
  const capacity = round(byDay.reduce((sum, row) => sum + row.capacity, 0));
  const free = round(
    loads.reduce((sum, row) => sum + Math.max(0, Number(row.capacity) - Number(row.load)), 0),
  );
  const freest = byDay
    .filter((row) => row.capacity > 0)
    .map((row) => ({ day: row.day, free: round(Math.max(0, row.capacity - row.load)) }))
    .sort((a, b) => b.free - a.free)[0];
  const overloaded = new Set(
    loads.filter((row) => Number(row.load) > Number(row.capacity)).map((row) => row.employee),
  );
  const backlogHours = round(
    backlog
      .filter((row) => match.backlog.has(row.id))
      .reduce((sum, row) => sum + Number(row.hours_to_plan), 0),
  );

  // Alertes : chaque équipe et jour au-delà de 75 %, avec le métier le plus chargé ce jour-là.
  const alerts: Alert[] = [];
  for (const team of byTeam) {
    for (const day of team.days) {
      if (day.capacity <= 0 ? day.load <= 0 : day.load / day.capacity <= RED) continue;
      const members = people.filter((row) => (row.team ?? "") === team.team);
      const ids = new Set(members.map((row) => row.id));
      const perTrade = new Map<string, { load: number; capacity: number }>();
      for (const row of assignments) {
        if (!ids.has(row.employee ?? "") || !row.start || localDay(row.start) !== day.day) continue;
        const entry = perTrade.get(row.trade_code) ?? { load: 0, capacity: 0 };
        entry.load += Number(row.hours);
        perTrade.set(row.trade_code, entry);
      }
      for (const row of loads) {
        if (!ids.has(row.employee) || row.day !== day.day) continue;
        const code = primaryCode.get(row.employee) ?? "";
        const entry = perTrade.get(code) ?? { load: 0, capacity: 0 };
        entry.capacity += Number(row.capacity);
        perTrade.set(code, entry);
      }
      const [trade, value] = [...perTrade].sort((a, b) => b[1].load - a[1].load)[0] ?? [
        "",
        { load: 0, capacity: 0 },
      ];
      alerts.push({
        level: "red",
        key: "teamDay",
        day: day.day,
        team: team.team,
        teamName: team.name,
        pct: pct(day.load, day.capacity),
        trade,
        tradeLoad: round(value.load),
        tradeCapacity: round(value.capacity),
      });
    }
  }
  alerts.sort((a, b) => ("pct" in b ? b.pct : 0) - ("pct" in a ? a.pct : 0));
  const shown = alerts.slice(0, 6);
  if (freest && freest.free > 0) shown.push({ level: "info", key: "freest", ...freest });
  if (backlogHours > 0)
    shown.push(
      backlogHours <= free
        ? { level: "info", key: "backlogFits", backlog: backlogHours, free, gap: 0 }
        : {
            level: "orange",
            key: "backlogGap",
            backlog: backlogHours,
            free,
            gap: round(backlogHours - free),
          },
    );
  if (!shown.some((alert) => alert.level === "red") && shown.length === 0)
    shown.push({ level: "info", key: "nothing" });

  return {
    kpis: {
      load,
      capacity,
      loadPct: pct(load, capacity),
      tightestTrade: byTrade[0] ?? null,
      freestDay: freest ?? null,
      backlogHours,
      overloadedPeople: overloaded.size,
      outOfWeek: assignments.filter((row) => row.out_of_week).length,
    },
    byDay,
    byTrade,
    byTeam,
    alerts: shown,
  };
}
