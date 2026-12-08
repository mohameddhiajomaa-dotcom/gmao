/** Une règle est complète quand sa valeur est saisie (ou que la condition n'en prend pas). */
import { NO_VALUE, type FieldDef } from "./types";

export function isComplete(field: FieldDef | undefined, operator: string, value: unknown): boolean {
  if (!field || !operator) return false;
  if (NO_VALUE.has(operator)) return true;
  if (Array.isArray(value)) {
    if (operator === "between") return value.length === 2 && value.every((item) => item !== "");
    return value.length > 0;
  }
  return value !== undefined && value !== null && String(value).trim() !== "";
}
