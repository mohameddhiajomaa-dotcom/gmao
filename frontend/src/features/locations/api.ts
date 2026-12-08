import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type Location = components["schemas"]["Location"];
export type LocationInput = components["schemas"]["LocationRequest"];
export type LocationUpdate = components["schemas"]["PatchedLocationRequest"];
export type LocationTreeNode = components["schemas"]["LocationTreeNode"];
export type LocationType = components["schemas"]["LocationTypeEnum"];

/** Portée d'un chargement de l'arbre : racines d'un site, ou enfants d'un emplacement. */
export type TreeScope = { site: string } | { parent: string };

export const locationsKeys = {
  all: ["locations"] as const,
  detail: (id: string) => ["locations", "detail", id] as const,
  tree: (scope: TreeScope) => ["locations", "tree", scope] as const,
  site: (siteId: string) => ["locations", "site", siteId] as const,
};

export async function fetchLocationChildren(scope: TreeScope): Promise<LocationTreeNode[]> {
  const { data, error } = await api.GET("/api/v1/locations/tree/", { params: { query: scope } });
  if (error || !data) throw error ?? new Error("Emplacements indisponibles");
  return data;
}

export function useLocation(id: string | undefined) {
  return useQuery({
    queryKey: locationsKeys.detail(id ?? ""),
    enabled: Boolean(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/locations/{id}/", {
        params: { path: { id: id as string } },
      });
      if (error || !data) throw error ?? new Error("Emplacement indisponible");
      return data;
    },
  });
}

/** Tous les emplacements d'un site (200 au plus), pour les listes de choix. */
export function useSiteLocations(siteId: string | undefined) {
  return useQuery({
    queryKey: locationsKeys.site(siteId ?? ""),
    enabled: Boolean(siteId),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/locations/", {
        params: { query: { site: siteId, page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("Emplacements indisponibles");
      return data.results;
    },
  });
}

function useInvalidate() {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: locationsKeys.all });
}

export function useCreateLocation() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async (body: LocationInput) => {
      const { data, error } = await api.POST("/api/v1/locations/", { body });
      if (error || !data) throw error ?? new Error("Création impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function useUpdateLocation(id: string) {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async (body: LocationUpdate) => {
      const { data, error } = await api.PATCH("/api/v1/locations/{id}/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Modification impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function useMoveLocation(id: string) {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async (parent: string | null) => {
      const { data, error } = await api.POST("/api/v1/locations/{id}/move/", {
        params: { path: { id } },
        body: { parent },
      });
      if (error || !data) throw error ?? new Error("Déplacement impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function useDeleteLocation() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/locations/{id}/", { params: { path: { id } } });
      if (error) throw error;
    },
    onSuccess: invalidate,
  });
}
