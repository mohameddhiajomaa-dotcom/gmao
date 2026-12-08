import { toast } from "sonner";
import { isApiError } from "@/lib/api/errors";
import type { BaseState } from "./api";
import type { TransitionRow } from "./sheet-api";

/** Libellé d'action d'une transition, selon l'état d'arrivée (et de départ pour la reprise). */
export function transitionLabelKey(row: TransitionRow, from: BaseState): string {
  if (row.base_state === "IN_PROGRESS" && from === "COMPLETED") return "workOrders.actions.resume";
  return `workOrders.actions.${row.base_state}`;
}

export function failedTransition(error: unknown, fallback: string) {
  if (isApiError(error) && error.code === "conditions_missing") {
    const conditions = (error.errors?.conditions as string[] | undefined) ?? [];
    toast.error(error.detail, { description: conditions.join(" · ") });
    return;
  }
  toast.error(isApiError(error) ? error.detail : fallback);
}
