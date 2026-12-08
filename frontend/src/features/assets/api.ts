import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { postForFile } from "@/lib/api/files";
import type { components } from "@/lib/api/schema";

export type Asset = components["schemas"]["Asset"];
export type AssetInput = components["schemas"]["AssetRequest"];
export type AssetUpdate = components["schemas"]["PatchedAssetRequest"];
export type AssetTreeNode = components["schemas"]["AssetTreeNode"];
export type AssetStatus = components["schemas"]["AssetStatusEnum"];
export type Criticality = components["schemas"]["CriticalityEnum"];
export type NodeType = components["schemas"]["NodeTypeEnum"];
export type AssetMovement = components["schemas"]["AssetMovement"];
export type CriticalityAssessment = components["schemas"]["CriticalityAssessment"];
export type AssetSupplier = components["schemas"]["AssetSupplier"];
export type AssetSupplierInput = components["schemas"]["AssetSupplierRequest"];
export type AssetSupplierRole = components["schemas"]["AssetSupplierRoleEnum"];

export type AssetListParams = {
  page: number;
  /** Filtre sur mesure (bloc 6.3) : arbre JSON. */
  where?: string;
  search: string;
  site?: string;
  location?: string;
  assetClass?: string;
  status?: AssetStatus;
  criticality?: Criticality;
  underWarranty?: boolean;
  template?: string;
  nodeType: NodeType;
};

export const assetsKeys = {
  all: ["assets"] as const,
  list: (params: AssetListParams) => ["assets", "list", params] as const,
  detail: (id: string) => ["assets", "detail", id] as const,
  tree: (scope: AssetTreeScope) => ["assets", "tree", scope] as const,
  movements: (id: string) => ["assets", "movements", id] as const,
  assessments: (id: string) => ["assets", "assessments", id] as const,
  suppliers: (id: string) => ["assets", "suppliers", id] as const,
};

/** Machines d'un emplacement, ou enfants d'un nœud. */
export type AssetTreeScope = { location: string } | { parent: string };

/** Paramètres de la liste, communs à l'affichage et à l'export. */
export function listQuery(params: AssetListParams) {
  return {
    page: params.page,
    where: params.where,
    search: params.search || undefined,
    site: params.site,
    location: params.location,
    asset_class: params.assetClass,
    status: params.status,
    criticality: params.criticality,
    under_warranty: params.underWarranty || undefined,
    template: params.template,
    node_type: params.nodeType,
  };
}

export function useAssets(params: AssetListParams) {
  return useQuery({
    queryKey: assetsKeys.list(params),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/assets/", {
        params: { query: listQuery(params) },
      });
      if (error || !data) throw error ?? new Error("Machines indisponibles");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

export function useAsset(id: string | null | undefined) {
  return useQuery({
    queryKey: assetsKeys.detail(id ?? ""),
    enabled: Boolean(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/assets/{id}/", {
        params: { path: { id: id as string } },
      });
      if (error || !data) throw error ?? new Error("Machine indisponible");
      return data;
    },
  });
}

/** Machines, sous-ensembles et composants d'un site (200 au plus), pour les listes de choix. */
export function useSiteAssets(siteId: string) {
  return useQuery({
    queryKey: ["assets", "site", siteId],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/assets/", {
        params: { query: { site: siteId, page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("Machines indisponibles");
      return data.results;
    },
  });
}

/** Machines et composants liés à un tiers (constructeur, intégrateur, SAV…). */
export function useCompanyMachines(companyId: string) {
  return useQuery({
    queryKey: ["assets", "company", companyId],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/companies/{id}/machines/", {
        params: { path: { id: companyId }, query: { page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("Machines indisponibles");
      return data.results;
    },
  });
}

export async function fetchAssetChildren(scope: AssetTreeScope): Promise<AssetTreeNode[]> {
  const { data, error } = await api.GET("/api/v1/assets/tree/", { params: { query: scope } });
  if (error || !data) throw error ?? new Error("Arbre indisponible");
  return data;
}

function useInvalidateAssets() {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: assetsKeys.all });
}

export function useCreateAsset() {
  const invalidate = useInvalidateAssets();
  return useMutation({
    mutationFn: async (body: AssetInput) => {
      const { data, error } = await api.POST("/api/v1/assets/", { body });
      if (error || !data) throw error ?? new Error("Création impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

/** Modification d'une fiche ; `body.version` est la version lue (409 si elle a changé). */
export function useUpdateAsset(id: string) {
  const invalidate = useInvalidateAssets();
  return useMutation({
    mutationFn: async (body: AssetUpdate) => {
      const { data, error } = await api.PATCH("/api/v1/assets/{id}/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Modification impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function useDeleteAsset() {
  const invalidate = useInvalidateAssets();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/assets/{id}/", { params: { path: { id } } });
      if (error) throw error;
    },
    onSuccess: invalidate,
  });
}

export function useChangeStatus(id: string) {
  const invalidate = useInvalidateAssets();
  return useMutation({
    mutationFn: async (body: { status: AssetStatus; reason: string }) => {
      const { data, error } = await api.POST("/api/v1/assets/{id}/change-status/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Changement de statut impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function useMoveAsset(id: string) {
  const invalidate = useInvalidateAssets();
  return useMutation({
    mutationFn: async (body: { location?: string | null; parent?: string; reason: string }) => {
      const { data, error } = await api.POST("/api/v1/assets/{id}/move/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Déplacement impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

/** Bloc 3.3 (E59) : machines installées sur le même emplacement. */
export function useNeighbours(locationId: string | null | undefined) {
  return useQuery({
    queryKey: ["assets", "neighbours", locationId],
    enabled: Boolean(locationId),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/assets/tree/", {
        params: { query: { location: locationId ?? undefined } },
      });
      if (error || !data) throw error ?? new Error("Machines voisines indisponibles");
      return data;
    },
  });
}

export function useMovements(id: string) {
  return useQuery({
    queryKey: assetsKeys.movements(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/assets/{id}/movements/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Mouvements indisponibles");
      return data.results;
    },
  });
}

export function useAssessments(id: string) {
  return useQuery({
    queryKey: assetsKeys.assessments(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/assets/{id}/criticality-assessments/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Évaluations indisponibles");
      return data.results;
    },
  });
}

export function useAssess(id: string) {
  const invalidate = useInvalidateAssets();
  return useMutation({
    mutationFn: async (body: { scores: Record<string, number>; comment: string }) => {
      const { data, error } = await api.POST("/api/v1/assets/{id}/criticality-assessments/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Évaluation impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function useAssetSuppliers(id: string) {
  return useQuery({
    queryKey: assetsKeys.suppliers(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/assets/{asset_pk}/suppliers/", {
        params: { path: { asset_pk: id } },
      });
      if (error || !data) throw error ?? new Error("Fournisseurs indisponibles");
      return data;
    },
  });
}

export function useSaveAssetSupplier(assetId: string) {
  const invalidate = useInvalidateAssets();
  return useMutation({
    mutationFn: async ({ id, body }: { id?: string; body: AssetSupplierInput }) => {
      if (id) {
        const { data, error } = await api.PATCH("/api/v1/assets/{asset_pk}/suppliers/{id}/", {
          params: { path: { asset_pk: assetId, id } },
          body,
        });
        if (error || !data) throw error ?? new Error("Enregistrement impossible");
        return data;
      }
      const { data, error } = await api.POST("/api/v1/assets/{asset_pk}/suppliers/", {
        params: { path: { asset_pk: assetId } },
        body,
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function useDeleteAssetSupplier(assetId: string) {
  const invalidate = useInvalidateAssets();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/assets/{asset_pk}/suppliers/{id}/", {
        params: { path: { asset_pk: assetId, id } },
      });
      if (error) throw error;
    },
    onSuccess: invalidate,
  });
}

/** Planche d'étiquettes PDF des machines choisies (100 au plus). */
export function downloadLabels(ids: string[]): Promise<void> {
  const today = new Date().toISOString().slice(0, 10).replaceAll("-", "");
  return postForFile("/api/v1/assets/labels/", { assets: ids }, `etiquettes-${today}.pdf`);
}
