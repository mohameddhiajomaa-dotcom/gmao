import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { useWorkOrderChanged } from "./sheet-api";

export type Mounting = components["schemas"]["MountingHistory"];
export type ReplaceableComponent = components["schemas"]["ReplaceableComponent"];
export type ReplaceComponentInput = components["schemas"]["ReplaceComponentRequest"];

const keys = {
  replaceable: (id: string) => ["work-orders", "replaceable-components", id] as const,
  replacements: (id: string) => ["work-orders", "replacements", id] as const,
  mountingHistory: (assetId: string, page: number) =>
    ["assets", "mounting-history", assetId, page] as const,
};

/** Composants de l'arbre de la machine de l'OT, avec leur pièce de remplacement. */
export function useReplaceableComponents(id: string, enabled = true) {
  return useQuery({
    queryKey: keys.replaceable(id),
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/work-orders/{id}/replaceable-components/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Composants indisponibles");
      return data;
    },
  });
}

/** Poses faites par l'OT (lot 12.1). */
export function useReplacements(id: string) {
  return useQuery({
    queryKey: keys.replacements(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/work-orders/{id}/replacements/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Remplacements indisponibles");
      return data;
    },
  });
}

/** Remplacement d'un composant (règle 5) : pièces, coûts, fiche et historiques se relisent. */
export function useReplaceComponent(id: string) {
  const queryClient = useQueryClient();
  const changed = useWorkOrderChanged(id);
  return useMutation({
    mutationFn: async (body: ReplaceComponentInput) => {
      const { data, error } = await api.POST("/api/v1/work-orders/{id}/replace-component/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Remplacement impossible");
      return data;
    },
    onSuccess: () => {
      for (const prefix of ["replacements", "replaceable-components", "parts", "costs"]) {
        void queryClient.invalidateQueries({ queryKey: ["work-orders", prefix, id] });
      }
      void queryClient.invalidateQueries({ queryKey: ["assets", "mounting-history"] });
      changed();
    },
  });
}

/** Poses et déposes d'un composant, ou de tout l'arbre d'une machine. */
export function useMountingHistory(assetId: string, page: number) {
  return useQuery({
    queryKey: keys.mountingHistory(assetId, page),
    placeholderData: keepPreviousData,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/assets/{id}/mounting-history/", {
        params: { path: { id: assetId }, query: { page } },
      });
      if (error || !data) throw error ?? new Error("Historique indisponible");
      return data;
    },
  });
}
