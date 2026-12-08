import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type LaborRate = components["schemas"]["LaborRate"];
export type LaborRateInput = components["schemas"]["LaborRateRequest"];
export type LaborRateUpdate = components["schemas"]["PatchedLaborRateRequest"];
export type RateSource = components["schemas"]["RateSourceEnum"];

const key = ["labor-rates"] as const;

/** Toutes les périodes (200 au plus : 10 ans d'historique pour 5 métiers × 4 catégories). */
export function useLaborRates() {
  return useQuery({
    queryKey: key,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/labor-rates/", {
        params: { query: { page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("Coûts horaires indisponibles");
      return data.results;
    },
  });
}

export function useCreateLaborRate() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: LaborRateInput) => {
      const { data, error } = await api.POST("/api/v1/labor-rates/", { body });
      if (error || !data) throw error ?? new Error("Création impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: key }),
  });
}

export function useUpdateLaborRate() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, body }: { id: string; body: LaborRateUpdate }) => {
      const { data, error } = await api.PATCH("/api/v1/labor-rates/{id}/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: key }),
  });
}

export function useDeleteLaborRate() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/labor-rates/{id}/", {
        params: { path: { id } },
      });
      if (error) throw error;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: key }),
  });
}
