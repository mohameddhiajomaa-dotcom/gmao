import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import type { KpiFilters } from "./api";

export type FailureAnalysis = components["schemas"]["FailureAnalysis"];

/** Bloc 1.2 : historique des défaillances, Pareto par mode, taux de classement. */
export function useFailureAnalysis(filters: KpiFilters, enabled = true) {
  return useQuery({
    queryKey: ["kpis", "failures", filters],
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/kpis/failures/", {
        params: {
          query: {
            site: filters.site || undefined,
            location: filters.location || undefined,
            asset: filters.asset || undefined,
            include_components: filters.includeComponents,
            from: filters.from || undefined,
            to: filters.to || undefined,
          },
        },
      });
      if (error || !data) throw error ?? new Error("Défaillances indisponibles");
      return data;
    },
  });
}
