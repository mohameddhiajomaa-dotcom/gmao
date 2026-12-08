import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type SearchResult = components["schemas"]["SearchResult"];

export function useGlobalSearch(q: string) {
  return useQuery({
    queryKey: ["search", q],
    enabled: q.trim().length >= 2,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/search/", { params: { query: { q } } });
      if (error || !data) throw error ?? new Error("Recherche indisponible");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}
