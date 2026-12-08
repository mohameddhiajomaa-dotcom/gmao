import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

/** EPI, accueils sécurité et intervenants externes (lot 23.1, E78). */
export type PpeIssue = components["schemas"]["PpeIssue"];
export type SafetyInduction = components["schemas"]["SafetyInduction"];
export type ExternalProfile = components["schemas"]["ExternalProfile"];
export type ExternalWorker = components["schemas"]["ExternalWorker"];

const key = ["safety"] as const;

export function usePpeIssues(employee: string) {
  return useQuery({
    queryKey: [...key, "ppe", employee],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/ppe-issues/", {
        params: { query: { employee, page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("EPI indisponibles");
      return data.results;
    },
  });
}

export function useInductions(employee: string) {
  return useQuery({
    queryKey: [...key, "inductions", employee],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/safety-inductions/", {
        params: { query: { employee, page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("Accueils indisponibles");
      return data.results;
    },
  });
}

export function useExternalProfile(employee: string) {
  return useQuery({
    queryKey: [...key, "external", employee],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/employees/{id}/external-profile/", {
        params: { path: { id: employee } },
      });
      if (error || !data) throw error ?? new Error("Profil indisponible");
      return data;
    },
  });
}

export function useExternalWorkers(company: string) {
  return useQuery({
    queryKey: [...key, "workers", company],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/external-workers/", {
        params: { query: { company } },
      });
      if (error || !data) throw error ?? new Error("Intervenants indisponibles");
      return data;
    },
  });
}

function useSafetyMutation<TInput, TResult>(run: (input: TInput) => Promise<TResult>) {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn: run, onSuccess: () => queryClient.invalidateQueries() });
}

export function useIssuePpe() {
  return useSafetyMutation(
    async (body: {
      employee: string;
      ppe_type: string;
      size?: string;
      quantity?: number;
      issued_on?: string | null;
      renewal_due_on?: string | null;
    }) => {
      const { data, error } = await api.POST("/api/v1/ppe-issues/", {
        body: body as components["schemas"]["PpeIssueRequest"],
      });
      if (error || !data) throw error ?? new Error("Dotation refusée");
      return data;
    },
  );
}

export function useRenewPpe() {
  return useSafetyMutation(async (id: string) => {
    const { data, error } = await api.POST("/api/v1/ppe-issues/{id}/renew/", {
      params: { path: { id } },
      body: {},
    });
    if (error || !data) throw error ?? new Error("Renouvellement refusé");
    return data;
  });
}

export function useReturnPpe() {
  return useSafetyMutation(async (id: string) => {
    const { data, error } = await api.POST("/api/v1/ppe-issues/{id}/return/", {
      params: { path: { id } },
    });
    if (error || !data) throw error ?? new Error("Retour refusé");
    return data;
  });
}

export function useSaveInduction() {
  return useSafetyMutation(
    async (body: {
      employee: string;
      site: string;
      completed_on: string;
      valid_until?: string | null;
      notes?: string;
    }) => {
      const { data, error } = await api.POST("/api/v1/safety-inductions/", {
        body: body as components["schemas"]["SafetyInductionRequest"],
      });
      if (error || !data) throw error ?? new Error("Accueil refusé");
      return data;
    },
  );
}

export function useSaveExternalProfile(employee: string) {
  return useSafetyMutation(async (body: components["schemas"]["ExternalProfileRequest"]) => {
    const { data, error } = await api.PUT("/api/v1/employees/{id}/external-profile/", {
      params: { path: { id: employee } },
      body,
    });
    if (error || !data) throw error ?? new Error("Profil refusé");
    return data;
  });
}
