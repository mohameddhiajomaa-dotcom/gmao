import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

/** Incidents et presque-accidents (lot 23.2, E78). */
export type SafetyIncident = components["schemas"]["SafetyIncident"];
export type IncidentStatus = components["schemas"]["IncidentStatusEnum"];
export type IncidentInput = components["schemas"]["IncidentCreateRequest"];

export type IncidentParams = {
  status?: IncidentStatus | "";
  workOrder?: string;
  employee?: string;
  page?: number;
};

export function useIncidents(params: IncidentParams, enabled = true) {
  return useQuery({
    queryKey: ["safety-incidents", params],
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/safety-incidents/", {
        params: {
          query: {
            status: params.status || undefined,
            work_order: params.workOrder,
            employee: params.employee,
            page: params.page,
          },
        },
      });
      if (error || !data) throw error ?? new Error("Incidents indisponibles");
      return data;
    },
  });
}

function useIncidentMutation<TInput, TResult>(run: (input: TInput) => Promise<TResult>) {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn: run, onSuccess: () => queryClient.invalidateQueries() });
}

export function useDeclareIncident() {
  return useIncidentMutation(async (body: IncidentInput) => {
    const { data, error } = await api.POST("/api/v1/safety-incidents/", { body });
    if (error || !data) throw error ?? new Error("Déclaration refusée");
    return data;
  });
}

export function useIncidentActions(id: string) {
  const path = { params: { path: { id } } };
  return {
    analyse: useIncidentMutation(async (body: { causes: string; corrective_actions: string }) => {
      const { data, error } = await api.POST("/api/v1/safety-incidents/{id}/analyse/", {
        ...path,
        body,
      });
      if (error || !data) throw error ?? new Error("Analyse refusée");
      return data;
    }),
    close: useIncidentMutation(async () => {
      const { data, error } = await api.POST("/api/v1/safety-incidents/{id}/close/", path);
      if (error || !data) throw error ?? new Error("Clôture refusée");
      return data;
    }),
    reopen: useIncidentMutation(async () => {
      const { data, error } = await api.POST("/api/v1/safety-incidents/{id}/reopen/", path);
      if (error || !data) throw error ?? new Error("Réouverture refusée");
      return data;
    }),
  };
}
