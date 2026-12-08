import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type AssetClass = components["schemas"]["AssetClass"];
export type AssetClassInput = components["schemas"]["AssetClassRequest"];
export type AssetClassKind = components["schemas"]["AssetClassKindEnum"];
export type AssetClassAttribute = components["schemas"]["AssetClassAttribute"];
export type AttributeInput = components["schemas"]["AssetClassAttributeRequest"];
export type AttributeDataType = components["schemas"]["DataTypeEnum"];
export type CriticalityGrid = components["schemas"]["CriticalityGrid"];
export type CriticalityGridInput = components["schemas"]["CriticalityGridInputRequest"];

export const assetClassesKeys = {
  all: ["asset-classes"] as const,
  list: (kind?: AssetClassKind) => ["asset-classes", "list", kind ?? "all"] as const,
  detail: (id: string) => ["asset-classes", "detail", id] as const,
};
const GRID_KEY = ["criticality-grid"] as const;

/** Familles (ou types) d'un genre, 200 au plus : petite table, chargée en entier. */
export function useAssetClasses(kind?: AssetClassKind) {
  return useQuery({
    queryKey: assetClassesKeys.list(kind),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/asset-classes/", {
        params: { query: { kind, page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("Familles indisponibles");
      return data.results;
    },
  });
}

export function useAssetClass(id: string | null | undefined) {
  return useQuery({
    queryKey: assetClassesKeys.detail(id ?? ""),
    enabled: Boolean(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/asset-classes/{id}/", {
        params: { path: { id: id as string } },
      });
      if (error || !data) throw error ?? new Error("Famille indisponible");
      return data;
    },
  });
}

function useInvalidate() {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: assetClassesKeys.all });
}

export function useSaveAssetClass() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async ({ id, body }: { id?: string; body: AssetClassInput }) => {
      if (id) {
        const { data, error } = await api.PATCH("/api/v1/asset-classes/{id}/", {
          params: { path: { id } },
          body,
        });
        if (error || !data) throw error ?? new Error("Enregistrement impossible");
        return data;
      }
      const { data, error } = await api.POST("/api/v1/asset-classes/", { body });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function useDeleteAssetClass() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/asset-classes/{id}/", {
        params: { path: { id } },
      });
      if (error) throw error;
    },
    onSuccess: invalidate,
  });
}

export function useSaveAttribute(classId: string) {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async ({ id, body }: { id?: string; body: AttributeInput }) => {
      if (id) {
        const { data, error } = await api.PATCH(
          "/api/v1/asset-classes/{asset_class_pk}/attributes/{id}/",
          { params: { path: { asset_class_pk: classId, id } }, body },
        );
        if (error || !data) throw error ?? new Error("Enregistrement impossible");
        return data;
      }
      const { data, error } = await api.POST("/api/v1/asset-classes/{asset_class_pk}/attributes/", {
        params: { path: { asset_class_pk: classId } },
        body,
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

/** Actions de l'éditeur d'attributs partagé (`AttributesEditor`) pour une famille de machines. */
export function useAttributeActions(classId: string) {
  const save = useSaveAttribute(classId);
  const remove = useDeleteAttribute(classId);
  return {
    save: (id: string | undefined, body: AttributeInput) => save.mutateAsync({ id, body }),
    remove: (id: string) => remove.mutateAsync(id),
  };
}

export function useDeleteAttribute(classId: string) {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE(
        "/api/v1/asset-classes/{asset_class_pk}/attributes/{id}/",
        { params: { path: { asset_class_pk: classId, id } } },
      );
      if (error) throw error;
    },
    onSuccess: invalidate,
  });
}

/** Unités de l'organisation, pour l'unité d'un attribut. */
export function useAllUnits() {
  return useQuery({
    queryKey: ["units", "all"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/units/", {
        params: { query: { page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("Unités indisponibles");
      return data.results;
    },
  });
}

export function useCriticalityGrid() {
  return useQuery({
    queryKey: GRID_KEY,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/criticality-grid/");
      if (error || !data) throw error ?? new Error("Grille indisponible");
      return data;
    },
  });
}

export function useSaveCriticalityGrid() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: CriticalityGridInput) => {
      const { data, error } = await api.PUT("/api/v1/criticality-grid/", { body });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: (grid) => queryClient.setQueryData(GRID_KEY, grid),
  });
}
