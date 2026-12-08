import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type Site = components["schemas"]["Site"];
export type SiteInput = components["schemas"]["SiteRequest"];
export type SiteListParams = { page: number; search: string };

export const sitesKeys = {
  all: ["sites"] as const,
  list: (params: SiteListParams) => ["sites", "list", params] as const,
};

export function useSites(params: SiteListParams) {
  return useQuery({
    queryKey: sitesKeys.list(params),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/sites/", {
        params: { query: { page: params.page, search: params.search || undefined } },
      });
      if (error || !data) throw error ?? new Error("Sites indisponibles");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

export function useSaveSite() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, values }: { id?: string; values: SiteInput }) => {
      const { data, error } = id
        ? await api.PATCH("/api/v1/sites/{id}/", { params: { path: { id } }, body: values })
        : await api.POST("/api/v1/sites/", { body: values });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: sitesKeys.all }),
  });
}

export function useDeleteSite() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/sites/{id}/", { params: { path: { id } } });
      if (error) throw error;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: sitesKeys.all }),
  });
}
