import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { uploadForm } from "@/lib/api/files";
import type { components } from "@/lib/api/schema";

export type SparePart = components["schemas"]["SparePart"];
export type BomLine = components["schemas"]["BomLine"];
export type BomLineInput = components["schemas"]["BomLineRequest"];
export type BomImportPreview = components["schemas"]["BomImportPreview"];
export type BomImportRow = components["schemas"]["BomImportRow"];
export type BomImportLine = components["schemas"]["BomImportLineRequest"];
export type BomImportResult = components["schemas"]["BomImportResult"];

export const bomKeys = {
  all: ["assets", "spare-parts"] as const,
  spareParts: (assetId: string) => ["assets", "spare-parts", assetId] as const,
};

/** Pièces de l'arbre d'un nœud : ses lignes, celles de ses descendants, les pièces de
 * remplacement des composants. */
export function useSpareParts(assetId: string, enabled = true) {
  return useQuery({
    queryKey: bomKeys.spareParts(assetId),
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/assets/{id}/spare-parts/", {
        params: { path: { id: assetId } },
      });
      if (error || !data) throw error ?? new Error("Pièces indisponibles");
      return data;
    },
  });
}

function useInvalidateBom() {
  const queryClient = useQueryClient();
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: bomKeys.all }),
      // « Où utilisé » des articles concernés.
      queryClient.invalidateQueries({ queryKey: ["items", "where-used"] }),
    ]);
}

/** Ligne propre à un nœud (`assetId`) : création ou modification. */
export function useSaveBomLine(assetId: string) {
  const invalidate = useInvalidateBom();
  return useMutation({
    mutationFn: async ({ id, body }: { id?: string; body: BomLineInput }) => {
      const path = { asset_pk: assetId };
      if (id) {
        const { data, error } = await api.PATCH("/api/v1/assets/{asset_pk}/bom/{id}/", {
          params: { path: { ...path, id } },
          body,
        });
        if (error || !data) throw error ?? new Error("Enregistrement impossible");
        return data;
      }
      const { data, error } = await api.POST("/api/v1/assets/{asset_pk}/bom/", {
        params: { path },
        body,
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function useDeleteBomLine(assetId: string) {
  const invalidate = useInvalidateBom();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/assets/{asset_pk}/bom/{id}/", {
        params: { path: { asset_pk: assetId, id } },
      });
      if (error) throw error;
    },
    onSuccess: invalidate,
  });
}

/** Liste du constructeur : aperçu des correspondances (rien n'est écrit). */
export function usePreviewBomImport(assetId: string) {
  return useMutation({
    mutationFn: (file: File) =>
      uploadForm<BomImportPreview>(`/api/v1/assets/${assetId}/bom/import/preview/`, { file }),
  });
}

/** Liste du constructeur : validation des lignes résolues (tout ou rien). */
export function useConfirmBomImport(assetId: string) {
  const invalidate = useInvalidateBom();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (rows: BomImportLine[]) => {
      const { data, error } = await api.POST("/api/v1/assets/{asset_pk}/bom/import/confirm/", {
        params: { path: { asset_pk: assetId } },
        body: { rows },
      });
      if (error || !data) throw error ?? new Error("Import impossible");
      return data;
    },
    onSuccess: () =>
      Promise.all([invalidate(), queryClient.invalidateQueries({ queryKey: ["items"] })]),
  });
}
