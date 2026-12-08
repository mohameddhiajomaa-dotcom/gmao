import type { FieldValues, Path, UseFormSetError } from "react-hook-form";
import i18n from "@/lib/i18n";

export type ApiErrorBody = {
  type: string;
  code: string;
  detail: string;
  errors: Record<string, unknown>;
};

export function isApiError(value: unknown): value is ApiErrorBody {
  return typeof value === "object" && value !== null && "type" in value && "detail" in value;
}

/**
 * Rattache les erreurs de champ renvoyées par l'API au formulaire.
 * Renvoie le message global à afficher, ou null s'il n'y a que des erreurs de champ.
 */
export function applyFieldErrors<T extends FieldValues>(
  error: unknown,
  setError: UseFormSetError<T>,
): string | null {
  if (!isApiError(error)) return i18n.t("common.unexpectedError");
  for (const [field, messages] of Object.entries(error.errors ?? {})) {
    if (Array.isArray(messages) && messages.length > 0) {
      setError(field as Path<T>, { type: "server", message: String(messages[0]) });
    }
  }
  return error.type === "validation_error" ? null : error.detail;
}
