import type { ViewTask, ViewWorkOrder } from "./offline/overlay";

/** Durée écoulée « 01:12:40 » depuis `since` (ISO). */
export function elapsed(since: string, now: number = Date.now()): string {
  const seconds = Math.max(0, Math.floor((now - new Date(since).getTime()) / 1000));
  const parts = [Math.floor(seconds / 3600), Math.floor((seconds % 3600) / 60), seconds % 60];
  return parts.map((value) => String(value).padStart(2, "0")).join(":");
}

export function clock(value: string | null | undefined, language: string): string {
  return value
    ? new Date(value).toLocaleTimeString(language, { hour: "2-digit", minute: "2-digit" })
    : "";
}

export function dateTime(value: string | null | undefined, language: string): string {
  return value
    ? new Date(value).toLocaleString(language, { dateStyle: "short", timeStyle: "short" })
    : "";
}

/** Créneau prévu : « 08:00–10:00 », précédé du jour s'il n'est pas aujourd'hui. */
export function slot(wo: ViewWorkOrder, language: string): string {
  if (!wo.planned_start) return "";
  const start = new Date(wo.planned_start);
  const today = new Date().toDateString() === start.toDateString();
  const day = today
    ? ""
    : `${start.toLocaleDateString(language, { weekday: "short", day: "numeric", month: "short" })} `;
  const end = wo.planned_end ? `–${clock(wo.planned_end, language)}` : "";
  return `${day}${clock(wo.planned_start, language)}${end}`;
}

/** Même règle que le serveur : une mesure hors de [min, max] est NOK. */
export function isOutOfRange(task: Pick<ViewTask, "expected_min" | "expected_max">, value: number) {
  const min = task.expected_min == null ? null : Number(task.expected_min);
  const max = task.expected_max == null ? null : Number(task.expected_max);
  return (min != null && value < min) || (max != null && value > max);
}

export function number(value: string | null | undefined): string {
  if (value == null || value === "") return "";
  const parsed = Number(value);
  return Number.isFinite(parsed) ? String(parseFloat(parsed.toFixed(4))) : String(value);
}

export type Groups = {
  inProgress: ViewWorkOrder[];
  today: ViewWorkOrder[];
  upcoming: ViewWorkOrder[];
  completed: ViewWorkOrder[];
};

/** Mes OT : en cours, du jour et en retard, à venir (7 jours), terminés. */
export function groupWorkOrders(workOrders: ViewWorkOrder[], now = new Date()): Groups {
  const endOfToday = new Date(now);
  endOfToday.setHours(23, 59, 59, 999);
  const sorted = [...workOrders].sort(
    (left, right) =>
      (left.planned_start ?? "").localeCompare(right.planned_start ?? "") ||
      left.priority - right.priority,
  );
  const groups: Groups = { inProgress: [], today: [], upcoming: [], completed: [] };
  for (const wo of sorted) {
    if (wo.base_state === "COMPLETED") groups.completed.push(wo);
    else if (wo.base_state === "IN_PROGRESS" || wo.timerStartedAt) groups.inProgress.push(wo);
    else if (
      !wo.planned_start ||
      new Date(wo.planned_start) <= endOfToday ||
      (wo.due_date && new Date(wo.due_date) < now)
    )
      groups.today.push(wo);
    else groups.upcoming.push(wo);
  }
  return groups;
}

export function isOverdue(wo: ViewWorkOrder, now = new Date()): boolean {
  return Boolean(wo.due_date && new Date(wo.due_date) < now && wo.base_state !== "COMPLETED");
}
