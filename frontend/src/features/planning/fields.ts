/** Filtre sur mesure du Planning (bloc 6.4, E63) : catalogue de champs, lecture des données
 *  chargées pour la période et application de l'arbre (dans le navigateur). */
import type { TFunction } from "i18next";
import { passes } from "@/features/filters/evaluate";
import {
  hasFieldOf,
  hasRules,
  type ConditionTree,
  type FieldDef,
  type FieldSource,
  type FieldType,
  type Option,
} from "@/features/filters/types";
import type { BacklogRow, PlanningEvent, PlanningEvents } from "./api";

const REF = ["in", "not_in", "empty", "not_empty"];
const OPERATORS: Record<FieldType, string[]> = {
  ref: REF,
  choice: REF,
  tree: ["in_tree", "not_in_tree"],
  text: ["contains", "not_contains", "eq", "starts", "empty", "not_empty"],
  number: ["eq", "ne", "lt", "lte", "gt", "gte", "between", "empty", "not_empty"],
  date: [
    "on",
    "before",
    "after",
    "between",
    "past",
    "next_days",
    "last_days",
    "empty",
    "not_empty",
  ],
  datetime: [
    "on",
    "before",
    "after",
    "between",
    "past",
    "next_days",
    "last_days",
    "empty",
    "not_empty",
  ],
  bool: ["is_true", "is_false"],
};

export const OT_KEYS = new Set([
  "wo_category",
  "wo_type",
  "priority",
  "base_state",
  "due_date",
  "pm_due_date",
  "out_of_week",
  "overdue",
  "asset",
  "asset_criticality",
  "location",
  "trade",
  "wo_team",
]);
export const PERSON_KEYS = new Set([
  "team",
  "person",
  "person_trade",
  "shift",
  "on_call",
  "absent",
  "peak_load_pct",
  "free_hours",
  "overloaded",
]);

export const CATEGORIES = [
  "CORRECTIVE",
  "PREVENTIVE_TIME",
  "PREVENTIVE_CONDITION",
  "PREDICTIVE",
  "IMPROVEMENT",
  "REGULATORY",
  "SAFETY",
];
export const PREVENTIVE = ["PREVENTIVE_TIME", "PREVENTIVE_CONDITION"];

type WorkRow = PlanningEvent | BacklogRow;
type Person = PlanningEvents["resources"][number];

export type PersonStats = {
  peakPct: number;
  freeHours: number;
  overloaded: boolean;
  shifts: Set<string>;
  onCall: boolean;
  absent: boolean;
};

/** Pic de charge, heures libres, surcharge, postes, astreinte et absence de chaque personne. */
export function personStats(data: PlanningEvents | undefined): Map<string, PersonStats> {
  const stats = new Map<string, PersonStats>();
  for (const person of data?.resources ?? [])
    stats.set(person.id, {
      peakPct: 0,
      freeHours: 0,
      overloaded: false,
      shifts: new Set(),
      onCall: false,
      absent: false,
    });
  for (const row of data?.loads ?? []) {
    const entry = stats.get(row.employee);
    if (!entry) continue;
    const load = Number(row.load);
    const capacity = Number(row.capacity);
    if (capacity > 0) entry.peakPct = Math.max(entry.peakPct, Math.round((load / capacity) * 100));
    else if (load > 0) entry.peakPct = Math.max(entry.peakPct, 999);
    entry.freeHours += Math.max(0, capacity - load);
    if (load > capacity) entry.overloaded = true;
  }
  for (const row of data?.shifts ?? []) stats.get(row.employee)?.shifts.add(row.code);
  for (const row of data?.on_call ?? []) {
    const entry = stats.get(row.employee);
    if (entry) entry.onCall = true;
  }
  for (const row of data?.absences ?? []) {
    const entry = stats.get(row.employee);
    if (entry) entry.absent = true;
  }
  return stats;
}

function tradeCodes(row: WorkRow): string[] {
  if ("trade_code" in row) return row.trade_code ? [row.trade_code] : [];
  return (row.trades ?? []).map((trade) => trade.code);
}

/** Valeur d'un champ d'OT (`undefined` pour un champ de personne : règle neutre). */
export function readWork(row: WorkRow, field: string): unknown {
  switch (field) {
    case "wo_category":
      return row.wo_category || null;
    case "wo_type":
      return row.wo_type;
    case "priority":
      return String(row.priority);
    case "base_state":
      return row.base_state;
    case "due_date":
      return "due_date" in row ? row.due_date : null;
    case "pm_due_date":
      return row.pm_due_date;
    case "out_of_week":
      return row.out_of_week;
    case "overdue":
      return row.overdue;
    case "asset":
      return row.machine?.id ?? null;
    case "asset_criticality":
      return row.asset_criticality || null;
    case "location":
      return (row.locations ?? []).map((entry) => entry.id);
    case "trade":
      return tradeCodes(row);
    case "wo_team":
      return row.team;
    default:
      return undefined;
  }
}

/** Valeur d'un champ de personne ou de charge (`undefined` pour un champ d'OT). */
export function readPerson(person: Person, stats: PersonStats | undefined, field: string): unknown {
  switch (field) {
    case "team":
      return person.team;
    case "person":
      return person.id;
    case "person_trade":
      return (person.trades ?? []).map((trade) => trade.id);
    case "shift":
      return [...(stats?.shifts ?? [])];
    case "on_call":
      return stats?.onCall ?? false;
    case "absent":
      return stats?.absent ?? false;
    case "peak_load_pct":
      return stats?.peakPct ?? 0;
    case "free_hours":
      return stats?.freeHours ?? 0;
    case "overloaded":
      return stats?.overloaded ?? false;
    default:
      return undefined;
  }
}

/** Champs du filtre du Planning, libellés traduits. */
export function planningFields(t: TFunction): FieldDef[] {
  const ot = t("planning.filter.groups.ot");
  const person = t("planning.filter.groups.person");
  const load = t("planning.filter.groups.load");
  const field = (key: string, group: string, type: FieldType, extra: Partial<FieldDef> = {}) => ({
    key,
    label: t(`planning.filter.fields.${key}`),
    group,
    type,
    operators: OPERATORS[type],
    ...extra,
  });
  return [
    field("wo_category", ot, "choice", {
      choices: CATEGORIES.map((code) => ({
        value: code,
        label: t(`planning.filter.categories.${code}`),
      })),
    }),
    field("wo_type", ot, "ref", { hasOptions: true }),
    field("priority", ot, "choice", {
      choices: [1, 2, 3, 4, 5].map((value) => ({ value: String(value), label: `P${value}` })),
    }),
    field("base_state", ot, "choice", {
      choices: ["APPROVED", "PLANNED", "WAITING_PARTS", "IN_PROGRESS"].map((code) => ({
        value: code,
        label: t(`workOrders.states.${code}`),
      })),
    }),
    field("due_date", ot, "datetime"),
    field("pm_due_date", ot, "date"),
    field("out_of_week", ot, "bool"),
    field("overdue", ot, "bool"),
    field("asset", ot, "ref", { hasOptions: true }),
    field("asset_criticality", ot, "choice", {
      choices: ["A", "B", "C"].map((value) => ({ value, label: value })),
    }),
    field("location", ot, "tree", { hasOptions: true }),
    field("trade", ot, "ref", { hasOptions: true }),
    field("wo_team", ot, "ref", { hasOptions: true }),
    field("team", person, "ref", { hasOptions: true }),
    field("person", person, "ref", { hasOptions: true }),
    field("person_trade", person, "ref", { hasOptions: true }),
    field("shift", person, "ref", { hasOptions: true }),
    field("on_call", person, "bool"),
    field("absent", person, "bool"),
    field("peak_load_pct", load, "number"),
    field("free_hours", load, "number"),
    field("overloaded", load, "bool"),
  ];
}

function sorted(map: Map<string, string>): Option[] {
  return [...map]
    .map(([id, label]) => ({ id, label }))
    .sort((a, b) => a.label.localeCompare(b.label));
}

/** Valeurs proposées pour chaque champ, tirées des données chargées (aucun appel serveur). */
export function optionsOf(
  field: string,
  data: PlanningEvents | undefined,
  backlog: BacklogRow[],
  noTeam: string,
): Option[] {
  const rows: WorkRow[] = [...(data?.assignments ?? []), ...backlog];
  const people = data?.resources ?? [];
  const map = new Map<string, string>();
  switch (field) {
    case "wo_type":
      rows.forEach((row) => row.wo_type && map.set(row.wo_type, row.wo_type_label));
      break;
    case "asset":
      rows.forEach(
        (row) =>
          row.machine && map.set(row.machine.id, `${row.machine.code} — ${row.machine.name}`),
      );
      break;
    case "location":
      rows.forEach((row) =>
        (row.locations ?? []).forEach((entry) => map.set(entry.id, entry.name)),
      );
      break;
    case "trade":
      rows.forEach((row) => tradeCodes(row).forEach((code) => map.set(code, code)));
      break;
    case "wo_team":
      rows.forEach((row) => row.team && map.set(row.team, row.team_name));
      break;
    case "team":
      people.forEach((person) => map.set(person.team ?? "", person.team_name || noTeam));
      map.delete("");
      break;
    case "person":
      people.forEach((person) => map.set(person.id, person.name));
      break;
    case "person_trade":
      people.forEach((person) =>
        (person.trades ?? []).forEach((trade) => map.set(trade.id, trade.code)),
      );
      break;
    case "shift":
      (data?.shifts ?? []).forEach((row) => map.set(row.code, row.code));
      break;
  }
  return sorted(map);
}

/** Source du constructeur et des pastilles du Planning. */
export function planningSource(
  data: PlanningEvents | undefined,
  backlog: BacklogRow[],
  t: TFunction,
): FieldSource {
  const fields = planningFields(t);
  const options = (field: string) => optionsOf(field, data, backlog, t("planning.noTeam"));
  return {
    fields,
    loadOptions: async (field, search) => {
      const needle = search.trim().toLowerCase();
      return options(field).filter((row) => row.label.toLowerCase().includes(needle));
    },
    // Une valeur absente des données de la période n'est pas supprimée : « (hors période) ».
    resolveLabels: async (field, ids) => {
      const known = new Map(options(field).map((row) => [row.id, row.label]));
      return ids.map((id) => ({ id, label: known.get(id) ?? t("planning.notInPeriod") }));
    },
    suggest: async (text) => {
      const needle = text.trim().toLowerCase();
      const result = [];
      for (const key of ["asset", "person", "team", "location", "wo_type"]) {
        const def = fields.find((row) => row.key === key);
        for (const row of options(key)) {
          if (!row.label.toLowerCase().includes(needle)) continue;
          result.push({
            field: key,
            field_label: def?.label ?? key,
            value: row.id,
            label: row.label,
          });
          if (result.length >= 8) return result;
        }
      }
      return result;
    },
  };
}

export type PlanningMatch = {
  people: Set<string>;
  assignments: Set<string>;
  backlog: Set<string>;
  active: boolean;
};

/** Identifiants qui passent le filtre. Une personne passe ses règles de personne et, si l'arbre
 *  a des règles d'OT, a au moins un OT de la période qui les passe ; pour le backlog, les règles
 *  de personne et de charge sont neutres. */
export function applyPlanningFilter(
  tree: ConditionTree,
  data: PlanningEvents | undefined,
  backlog: BacklogRow[],
  fields: FieldDef[],
  now: Date = new Date(),
): PlanningMatch {
  const people = data?.resources ?? [];
  const assignments = data?.assignments ?? [];
  if (!hasRules(tree))
    return {
      people: new Set(people.map((row) => row.id)),
      assignments: new Set(assignments.map((row) => row.id)),
      backlog: new Set(backlog.map((row) => row.id)),
      active: false,
    };
  const types = new Map(fields.map((row) => [row.key, row.type]));
  const typeOf = (key: string) => types.get(key);
  const stats = personStats(data);
  const byId = new Map(people.map((row) => [row.id, row]));
  const matchedAssignments = new Set<string>();
  const peopleWithMatch = new Set<string>();
  for (const row of assignments) {
    const person = row.employee ? byId.get(row.employee) : undefined;
    const read = (field: string) => {
      const value = readWork(row, field);
      if (value !== undefined) return value;
      return person ? readPerson(person, stats.get(person.id), field) : undefined;
    };
    if (passes(tree, read, typeOf, now)) {
      matchedAssignments.add(row.id);
      if (row.employee) peopleWithMatch.add(row.employee);
    }
  }
  const needsWork = hasFieldOf(tree, OT_KEYS);
  const matchedPeople = new Set<string>();
  for (const person of people) {
    const ok = passes(
      tree,
      (field) => readPerson(person, stats.get(person.id), field),
      typeOf,
      now,
    );
    if (ok && (!needsWork || peopleWithMatch.has(person.id))) matchedPeople.add(person.id);
  }
  const matchedBacklog = new Set(
    backlog
      .filter((row) => passes(tree, (field) => readWork(row, field), typeOf, now))
      .map((row) => row.id),
  );
  return {
    people: matchedPeople,
    assignments: matchedAssignments,
    backlog: matchedBacklog,
    active: true,
  };
}

/** Nombre d'OT (affectations de la période et backlog) ou de personnes par valeur d'un champ. */
export function fieldCounts(
  field: string,
  data: PlanningEvents | undefined,
  backlog: BacklogRow[],
): Map<string, number> {
  const counts = new Map<string, number>();
  const add = (values: unknown) => {
    const list = Array.isArray(values)
      ? values
      : values === null || values === undefined
        ? []
        : [values];
    for (const value of list) counts.set(String(value), (counts.get(String(value)) ?? 0) + 1);
  };
  if (PERSON_KEYS.has(field)) {
    const stats = personStats(data);
    for (const person of data?.resources ?? [])
      add(readPerson(person, stats.get(person.id), field));
    return counts;
  }
  const seen = new Set<string>();
  for (const row of data?.assignments ?? []) {
    if (seen.has(row.work_order)) continue;
    seen.add(row.work_order);
    add(readWork(row, field));
  }
  for (const row of backlog) add(readWork(row, field));
  return counts;
}

export type Preset = { id: string; label: string; tree: ConditionTree };

/** Filtres rapides du Planning. */
export function planningPresets(
  t: TFunction,
  myTeams: string[],
  period: { from: string; to: string } | null,
): Preset[] {
  const rule = (field: string, operator: string, value?: unknown) => ({ field, operator, value });
  const presets: Preset[] = [];
  if (myTeams.length)
    presets.push({
      id: "mine",
      label: t("planning.presets.mine"),
      tree: { op: "and", rules: [rule("team", "in", myTeams)] },
    });
  presets.push({
    id: "preventive",
    label: t("planning.presets.preventive"),
    tree: {
      op: "and",
      rules: [
        rule("wo_category", "in", PREVENTIVE),
        ...(period ? [rule("pm_due_date", "between", [period.from, period.to])] : []),
      ],
    },
  });
  presets.push(
    {
      id: "out-of-week",
      label: t("planning.presets.outOfWeek"),
      tree: { op: "and", rules: [rule("out_of_week", "is_true")] },
    },
    {
      id: "overloaded",
      label: t("planning.presets.overloaded"),
      tree: { op: "and", rules: [rule("overloaded", "is_true")] },
    },
    {
      id: "urgent",
      label: t("planning.presets.urgent"),
      tree: { op: "and", rules: [rule("priority", "in", ["1"])] },
    },
    {
      id: "free",
      label: t("planning.presets.free"),
      tree: { op: "and", rules: [rule("peak_load_pct", "lte", 60)] },
    },
  );
  return presets;
}
