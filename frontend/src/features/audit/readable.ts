import { formatAmount } from "@/features/kpis/format";
import { formatDay } from "@/lib/format";
import type { AuditEntry } from "./api";
import { formatTimestamp } from "./format";

type Change = AuditEntry["changes"][number];
const EMPTY = "—";

function raw(value: unknown): string {
  if (value === null || value === undefined || value === "") return EMPTY;
  if (Array.isArray(value)) return value.length ? value.map(raw).join(", ") : EMPTY;
  if (typeof value === "boolean") return value ? "✓" : "✗";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

/** Valeur lisible d'un champ modifié : le texte du serveur (libellé, nom de l'objet lié, Oui/Non)
 * sinon la valeur brute mise en forme selon sa nature (nombre, date, date et heure). */
export function readable(
  change: Change,
  side: "old" | "new",
  language: string,
  timeZone: string,
): string {
  const value = change[side];
  const display = side === "old" ? change.old_display : change.new_display;
  if (display) return display;
  if (value === null || value === undefined || value === "") return EMPTY;
  if (change.kind === "number") return formatAmount(String(value), language).replace(/,000$/, "");
  if (change.kind === "date") return formatDay(String(value), language);
  if (change.kind === "datetime") return formatTimestamp(String(value), language, timeZone);
  return raw(value);
}
