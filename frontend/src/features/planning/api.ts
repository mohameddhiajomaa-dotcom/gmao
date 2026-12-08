import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type BacklogRow = components["schemas"]["BacklogRow"];
export type PlanningEvents = components["schemas"]["PlanningEvents"];
export type PlanningEvent = components["schemas"]["PlanningEvent"];
export type ToReassignRow = components["schemas"]["ToReassign"];
export type Candidate = components["schemas"]["Candidate"];
export type LoadCapacity = components["schemas"]["LoadCapacity"];

const key = ["planning"] as const;
const fail = (message: string) => new Error(message);

export function useBacklog(site: string | null, team: string) {
  return useQuery({
    queryKey: [...key, "backlog", site, team],
    enabled: Boolean(site),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/planning/backlog/", {
        params: { query: { site: site ?? "", team: team || undefined } },
      });
      if (error || !data) throw error ?? fail("Backlog indisponible");
      return data;
    },
  });
}

export function usePlanningEvents(
  site: string | null,
  range: { from: string; to: string } | null,
  team: string,
) {
  return useQuery({
    queryKey: [...key, "events", site, range?.from, range?.to, team],
    enabled: Boolean(site && range),
    placeholderData: keepPreviousData,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/planning/events/", {
        params: {
          query: {
            site: site ?? "",
            from: range?.from ?? "",
            to: range?.to ?? "",
            team: team || undefined,
          },
        },
      });
      if (error || !data) throw error ?? fail("Planning indisponible");
      return data;
    },
  });
}

export function useToReassign(site: string | null) {
  return useQuery({
    queryKey: [...key, "to-reassign", site],
    enabled: Boolean(site),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/planning/to-reassign/", {
        params: { query: { site: site ?? "" } },
      });
      if (error || !data) throw error ?? fail("Liste indisponible");
      return data;
    },
  });
}

export function useCandidates(workOrder: string, start: string | null, end: string | null) {
  return useQuery({
    queryKey: [...key, "candidates", workOrder, start, end],
    enabled: Boolean(start && end),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/planning/candidates/", {
        params: { query: { work_order: workOrder, start: start ?? "", end: end ?? "" } },
      });
      if (error || !data) throw error ?? fail("Candidats indisponibles");
      return data;
    },
  });
}

export function useLoadCapacity(site: string | null, from: string | null, team: string) {
  return useQuery({
    queryKey: [...key, "load", site, from, team],
    enabled: Boolean(site && from),
    placeholderData: keepPreviousData,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/planning/load-capacity/", {
        params: {
          query: { site: site ?? "", from: from ?? "", weeks: 4, team: team || undefined },
        },
      });
      if (error || !data) throw error ?? fail("Charge indisponible");
      return data;
    },
  });
}

export type ScheduleInput = {
  /** Affectation à déplacer ; absent : dépôt d'un OT du backlog. */
  assignment?: string;
  work_order?: string;
  employee: string;
  start: string;
  end: string;
  override_reason?: string;
  /** Bloc 6.2 : confirmation d'un déplacement contrôlé ; absent = non confirmé. */
  confirm_reason?: string | null;
  /** Libellé de l'OT pour la fiche de confirmation (non envoyé). */
  label?: string;
};

/** Réponse 409 d'un déplacement à confirmer (bloc 6.2). */
export type ConfirmationNeeded = {
  detail: string;
  confirmation: components["schemas"]["MoveChecks"];
};

export function isConfirmationNeeded(value: unknown): value is ConfirmationNeeded {
  return typeof value === "object" && value !== null && "confirmation" in value;
}

export function useSchedule() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ assignment, ...input }: ScheduleInput) => {
      const body: Omit<ScheduleInput, "assignment" | "label"> = { ...input };
      delete (body as ScheduleInput).label;
      const { data, error } = assignment
        ? await api.PATCH("/api/v1/planning/assignments/{id}/", {
            params: { path: { id: assignment } },
            body: body as never,
          })
        : await api.POST("/api/v1/planning/assignments/", { body: body as never });
      if (error || !data) throw error ?? fail("Affectation impossible");
      return data;
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: key }),
  });
}
