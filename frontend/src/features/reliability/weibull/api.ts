import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

/** Loi de Weibull (lot 29.2, E85) : analyses enregistrées et calcul. */
export type WeibullAnalysis = components["schemas"]["WeibullAnalysis"];
export type WeibullInput = components["schemas"]["WeibullInputRequest"];
export type WeibullFilters = {
  asset?: string;
  asset_class?: string;
  site?: string;
  for_asset?: string;
};

const KEY = ["weibull"] as const;
const LATEST = 20;

export function useWeibullAnalyses(filters: WeibullFilters = {}, enabled = true) {
  return useQuery({
    queryKey: [...KEY, filters],
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/reliability/weibull/", {
        params: { query: { ...filters, page_size: LATEST } },
      });
      if (error || !data) throw error ?? new Error("Analyses indisponibles");
      return data.results;
    },
  });
}

export function useCreateWeibull() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: WeibullInput) => {
      const { data, error } = await api.POST("/api/v1/reliability/weibull/", { body });
      if (error || !data) throw error ?? new Error("Calcul impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: KEY }),
  });
}
