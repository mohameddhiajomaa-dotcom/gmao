import { isApiError } from "@/lib/api/errors";

function flatten(value: unknown): string[] {
  if (typeof value === "string") return [value];
  if (Array.isArray(value)) return value.flatMap(flatten);
  if (value && typeof value === "object") return Object.values(value).flatMap(flatten);
  return [];
}

/** Message à afficher pour une erreur de l'API (règle métier ou erreurs de champs, lignes
 *  comprises), sinon `fallback`. */
export function errorMessage(error: unknown, fallback: string): string {
  if (!isApiError(error)) return fallback;
  const messages = flatten(error.errors ?? {});
  return messages.length > 0 ? messages.join(" ") : error.detail || fallback;
}
