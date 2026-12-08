import { isApiError } from "@/lib/api/errors";

/** Valeurs des listes du plan d'usine (mêmes codes que l'API). */
export const ZONE_TYPES = ["WORKSHOP", "LINE", "DANGER", "ATEX", "STORAGE", "OTHER"] as const;
export const ATEX_ZONES = ["0", "1", "2", "20", "21", "22"] as const;
export const POINT_TYPES = [
  "ELECTRICAL_ISOLATOR",
  "VALVE",
  "ELECTRICAL_CABINET",
  "FIRE_EXTINGUISHER",
  "EMERGENCY_SHOWER",
  "FIRST_AID",
  "ASSEMBLY_POINT",
  "OTHER",
] as const;
export const ENERGY_TYPES = [
  "ELECTRICAL",
  "PNEUMATIC",
  "HYDRAULIC",
  "MECHANICAL",
  "THERMAL",
  "OTHER",
] as const;
/** Message lisible d'une erreur d'API (premier message de champ, sinon le détail). */
export function errorText(failure: unknown, fallback: string): string {
  if (!isApiError(failure)) return fallback;
  const field = Object.values(failure.errors ?? {}).flat()[0];
  return field ? String(field) : failure.detail || fallback;
}
