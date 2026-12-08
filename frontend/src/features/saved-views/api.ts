import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type SavedView = components["schemas"]["SavedView"];
export type SavedViewResource = components["schemas"]["SavedViewResourceEnum"];

export function useSavedViews(resource: SavedViewResource) {
  return useQuery({
    queryKey: ["saved-views", resource],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/saved-views/", {
        params: { query: { resource, page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("Vues indisponibles");
      return data.results;
    },
  });
}

export function useCreateView(resource: SavedViewResource) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: {
      name: string;
      filters: Record<string, unknown>;
      is_shared: boolean;
      is_default: boolean;
      /** Bloc 6.3 : épinglée dans « Mes filtres ». */
      is_pinned?: boolean;
    }) => {
      const { data, error } = await api.POST("/api/v1/saved-views/", {
        body: { resource, ...body },
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["saved-views", resource] }),
  });
}

export function useDeleteView(resource: SavedViewResource) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/saved-views/{id}/", {
        params: { path: { id } },
      });
      if (error) throw error;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["saved-views", resource] }),
  });
}
