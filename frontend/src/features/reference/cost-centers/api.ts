import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type CostCenter = components["schemas"]["CostCenter"];
export type CostCenterInput = components["schemas"]["CostCenterRequest"];

const keys = { all: ["cost-centers"] as const };

export function useCostCenters(site: string | null, page: number) {
  return useQuery({
    queryKey: ["cost-centers", "list", site, page],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/cost-centers/", {
        params: { query: { page, site: site ?? undefined } },
      });
      if (error || !data) throw error ?? new Error("Centres de coût indisponibles");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

/** Bloc 3.3 (E59) : centres de coût actifs d'un site (choix sur la fiche machine). */
export function useSiteCostCenters(site: string | null | undefined) {
  return useQuery({
    queryKey: ["cost-centers", "site", site],
    enabled: Boolean(site),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/cost-centers/", {
        params: { query: { site: site ?? undefined, is_active: true, page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("Centres de coût indisponibles");
      return data.results;
    },
  });
}

export function useSaveCostCenter() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, values }: { id?: string; values: CostCenterInput }) => {
      const { data, error } = id
        ? await api.PATCH("/api/v1/cost-centers/{id}/", { params: { path: { id } }, body: values })
        : await api.POST("/api/v1/cost-centers/", { body: values });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.all }),
  });
}

export function useDeleteCostCenter() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/cost-centers/{id}/", {
        params: { path: { id } },
      });
      if (error) throw error;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.all }),
  });
}
