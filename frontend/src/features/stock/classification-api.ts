import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type ItemScoring = components["schemas"]["ItemScoring"];
export type ItemClassification = components["schemas"]["ItemClassification"];
export type ClassificationMatrix = components["schemas"]["ClassificationMatrix"];
export type ItemPolicy = components["schemas"]["ItemPolicy"];
export type SupplyPolicy = components["schemas"]["SupplyPolicyEnum"];
export type Comparisons = Record<string, number>;

export const SUPPLY_POLICIES: SupplyPolicy[] = [
  "JUST_IN_TIME",
  "CALENDAR",
  "REORDER_POINT",
  "ON_DEMAND",
];
export const IMPORTANCES = ["A", "B", "C"] as const;
export const REGULARITIES = ["X", "Y", "Z"] as const;
export const FREQUENCIES = ["F", "S", "N"] as const;

export interface ClassificationFilters {
  importance?: string;
  xyz?: string;
  fsn?: string;
  toConfirm?: boolean;
  search?: string;
  page?: number;
}

export const classificationKeys = {
  all: ["classification"] as const,
  scoring: ["classification", "scoring"] as const,
  preview: (comparisons: Comparisons) => ["classification", "preview", comparisons] as const,
  list: (filters: ClassificationFilters) => ["classification", "list", filters] as const,
  matrix: ["classification", "matrix"] as const,
  item: (itemId: string) => ["classification", "item", itemId] as const,
};

export function useItemScoring() {
  return useQuery({
    queryKey: classificationKeys.scoring,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/item-scoring/");
      if (error || !data) throw error ?? new Error("Pondération indisponible");
      return data;
    },
  });
}

export function useItemScoringPreview(comparisons: Comparisons) {
  return useQuery({
    queryKey: classificationKeys.preview(comparisons),
    queryFn: async () => {
      const { data, error } = await api.POST("/api/v1/item-scoring/preview/", {
        body: { comparisons },
      });
      if (error || !data) throw error ?? new Error("Aperçu indisponible");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

export function useSaveItemScoring() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (comparisons: Comparisons) => {
      const { data, error } = await api.PUT("/api/v1/item-scoring/", { body: { comparisons } });
      if (error || !data) throw error ?? new Error("Pondération refusée");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: classificationKeys.all }),
  });
}

export const CLASSIFICATION_PAGE_SIZE = 50;

export function useClassifications(filters: ClassificationFilters) {
  return useQuery({
    queryKey: classificationKeys.list(filters),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/item-classifications/", {
        params: {
          query: {
            importance: filters.importance || undefined,
            xyz: filters.xyz || undefined,
            fsn: filters.fsn || undefined,
            to_confirm: filters.toConfirm ? true : undefined,
            search: filters.search || undefined,
            page: filters.page ?? 1,
            page_size: CLASSIFICATION_PAGE_SIZE,
          },
        },
      });
      if (error || !data) throw error ?? new Error("Classification indisponible");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

export function useClassificationMatrix() {
  return useQuery({
    queryKey: classificationKeys.matrix,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/item-classifications/matrix/");
      if (error || !data) throw error ?? new Error("Matrice indisponible");
      return data;
    },
  });
}

export function useRecomputeClassification() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/v1/item-classifications/recompute/");
      if (error || !data) throw error ?? new Error("Recalcul refusé");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: classificationKeys.all }),
  });
}

export function useConfirmPolicies() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (items: string[]) => {
      const { data, error } = await api.POST("/api/v1/item-classifications/confirm/", {
        body: { items },
      });
      if (error || !data) throw error ?? new Error("Confirmation refusée");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: classificationKeys.all }),
  });
}

/** Classification d'un article (null tant qu'il n'a pas été classé). */
export function useItemClassification(itemId: string) {
  return useQuery({
    queryKey: classificationKeys.item(itemId),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/item-classifications/", {
        params: { query: { item: itemId } },
      });
      if (error || !data) throw error ?? new Error("Classification indisponible");
      return data.results[0] ?? null;
    },
  });
}

export function useSetItemPolicy(itemId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: {
      supply_policy: SupplyPolicy | "";
      count_frequency_days: number | null;
    }) => {
      const { data, error } = await api.PATCH("/api/v1/items/{id}/supply-policy/", {
        params: { path: { id: itemId } },
        body,
      });
      if (error || !data) throw error ?? new Error("Politique refusée");
      return data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: classificationKeys.all });
      void queryClient.invalidateQueries({ queryKey: ["items"] });
    },
  });
}
