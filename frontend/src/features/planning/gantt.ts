/** Fonctions pures du Gantt (bloc 6.1) : niveau de charge, plage horaire, recalage sur le poste,
 *  synthèse par équipe et plage couverte par les postes d'un site. */

export type LoadLevel = "none" | "low" | "mid" | "high";

/** Seuils fixés par l'utilisateur (2026-11-18) : ≤ 60 % vert, ≤ 75 % orange, au-delà rouge. */
const LOW = 0.6;
const MID = 0.75;

export function loadLevel(load: number, capacity: number): LoadLevel {
  if (capacity <= 0) return load > 0 ? "high" : "none";
  const ratio = load / capacity;
  if (ratio <= LOW) return "low";
  if (ratio <= MID) return "mid";
  return "high";
}

export const LEVEL_CLASSES: Record<LoadLevel, string> = {
  none: "bg-muted text-muted-foreground",
  low: "bg-emerald-100 text-emerald-900 dark:bg-emerald-950 dark:text-emerald-100",
  mid: "bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-100",
  high: "bg-red-100 text-red-900 dark:bg-red-950 dark:text-red-100",
};

export const LEVEL_COLORS: Record<LoadLevel, string> = {
  none: "#9ca3af",
  low: "#059669",
  mid: "#d97706",
  high: "#dc2626",
};

/** Couleurs des priorités (conception 04 § 2.5) : liseré gauche des cartes du Gantt (refonte 2). */
export const PRIORITY_COLORS = {
  1: "#dc2626",
  2: "#ea580c",
  3: "#d97706",
  4: "#2563eb",
  5: "#6b7280",
} as const;

export type AssignmentLook = { stripe: string; reassign: boolean; overridden: boolean };

/** Couleur d'une priorité, bornée de 1 à 5. */
export function priorityColor(priority: number): string {
  const level = Math.min(Math.max(Math.round(priority), 1), 5) as 1 | 2 | 3 | 4 | 5;
  return PRIORITY_COLORS[level];
}

/** Apparence d'une affectation : liseré de sa priorité (bornée de 1 à 5), « à réaffecter »
 *  (bordure tiretée) et « forcée » (point violet). */
export function assignmentLook(event: {
  priority: number;
  to_reassign: boolean;
  check_result: string | null;
}): AssignmentLook {
  return {
    stripe: priorityColor(event.priority),
    reassign: event.to_reassign,
    overridden: event.check_result === "OVERRIDDEN",
  };
}

export type TeamLoad = {
  load: number;
  capacity: number;
  ratio: number;
  percent: number;
  level: LoadLevel;
};

/** Charge d'une équipe un jour : proportion bornée à 1 pour la jauge, pourcentage réel ; sans
 *  capacité mais avec de la charge, jauge pleine (100 %) et niveau rouge. */
export function teamLoad(load: number, capacity: number): TeamLoad {
  const level = loadLevel(load, capacity);
  if (capacity <= 0) {
    const full = load > 0 ? 1 : 0;
    return { load, capacity, ratio: full, percent: full * 100, level };
  }
  return {
    load,
    capacity,
    ratio: Math.min(load / capacity, 1),
    percent: Math.round((load / capacity) * 100),
    level,
  };
}

/** Initiales d'une personne (deux premiers mots) pour sa pastille dans le Gantt. */
export function initials(name: string): string {
  return name
    .trim()
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((word) => word[0].toUpperCase())
    .join("");
}

const pad = (value: number) => String(value).padStart(2, "0");

function localDay(value: Date): string {
  return `${value.getFullYear()}-${pad(value.getMonth() + 1)}-${pad(value.getDate())}`;
}

function minutesOf(value: Date): number {
  return value.getHours() * 60 + value.getMinutes();
}

type Span = { start: string; end: string };

/** Plage horaire du Gantt : du plus tôt au plus tard des postes ; 24 h avec un poste de nuit. */
export function timeWindow(shifts: Span[]): { slotMinTime: string; slotMaxTime: string } {
  if (shifts.length === 0) return { slotMinTime: "05:00:00", slotMaxTime: "23:00:00" };
  let earliest = 24 * 60;
  let latest = 0;
  for (const shift of shifts) {
    const start = new Date(shift.start);
    const end = new Date(shift.end);
    const endMinutes = minutesOf(end);
    if (localDay(end) !== localDay(start)) {
      if (endMinutes > 0) return { slotMinTime: "00:00:00", slotMaxTime: "24:00:00" };
      latest = 24 * 60;
    } else {
      latest = Math.max(latest, endMinutes);
    }
    earliest = Math.min(earliest, minutesOf(start));
  }
  const from = Math.floor(earliest / 60);
  const to = Math.min(24, Math.ceil(latest / 60));
  return { slotMinTime: `${pad(from)}:00:00`, slotMaxTime: `${pad(to)}:00:00` };
}

/** Dépôt hors du poste : recalé au début du poste qui commence le même jour, durée gardée. */
export function snapToShift(
  start: Date,
  end: Date,
  shifts: (Span & { code: string })[],
): { start: Date; end: Date; code: string | null } {
  const at = start.getTime();
  const inside = shifts.some(
    (shift) => new Date(shift.start).getTime() <= at && at < new Date(shift.end).getTime(),
  );
  if (inside) return { start, end, code: null };
  const day = localDay(start);
  const shift = shifts
    .filter((row) => localDay(new Date(row.start)) === day)
    .sort((a, b) => new Date(a.start).getTime() - new Date(b.start).getTime())[0];
  if (!shift) return { start, end, code: null };
  const snapped = new Date(shift.start);
  return {
    start: snapped,
    end: new Date(snapped.getTime() + (end.getTime() - start.getTime())),
    code: shift.code,
  };
}

type DayLoad = { load: number; capacity: number };

/** Charge et capacité de chaque équipe (clé `none` : sans équipe) pour chaque jour. */
export function teamDays(
  resources: { id: string; team: string | null }[],
  loads: { employee: string; day: string; load: string; capacity: string }[],
): Map<string, Map<string, DayLoad>> {
  const teamOf = new Map(resources.map((row) => [row.id, row.team ?? "none"]));
  const result = new Map<string, Map<string, DayLoad>>();
  for (const row of loads) {
    const team = teamOf.get(row.employee);
    if (team === undefined) continue;
    const days = result.get(team) ?? new Map<string, DayLoad>();
    const current = days.get(row.day) ?? { load: 0, capacity: 0 };
    days.set(row.day, {
      load: current.load + Number(row.load),
      capacity: current.capacity + Number(row.capacity),
    });
    result.set(team, days);
  }
  return result;
}

function clock(value: string): number {
  const [hours = 0, minutes = 0] = value.split(":").map(Number);
  return hours * 60 + minutes;
}

/** Plage couverte par les postes d'un site : premier début → dernière fin (nuit comprise). */
export function coverage(
  shifts: { start_time: string; end_time: string }[],
): { from: string; to: string; nextDay: boolean; hours: number } | null {
  if (shifts.length === 0) return null;
  let first = 24 * 60;
  let last = 0;
  for (const shift of shifts) {
    const start = clock(shift.start_time);
    const end = clock(shift.end_time);
    first = Math.min(first, start);
    last = Math.max(last, end <= start ? end + 24 * 60 : end);
  }
  const format = (minutes: number) => `${pad(Math.floor(minutes / 60) % 24)}:${pad(minutes % 60)}`;
  return {
    from: format(first),
    to: format(last),
    nextDay: last >= 24 * 60,
    hours: Math.min(24 * 60, last - first) / 60,
  };
}
