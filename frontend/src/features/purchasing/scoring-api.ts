import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { purchasingKeys } from "./api";

export type SupplierScoring = components["schemas"]["SupplierScoring"];
export type ItemRanking = components["schemas"]["ItemRanking"];
export type RankingRow = components["schemas"]["RankingRow"];
export type RankingSummary = components["schemas"]["RankingSummary"];
export type Comparisons = Record<string, number>;

export const CRITERIA = ["PRICE", "LEAD_TIME", "ON_TIME", "CONFORMITY"] as const;
export type Criterion = (typeof CRITERIA)[number];

export function useSupplierScoring() {
  return useQuery({
    queryKey: [...purchasingKeys.all, "scoring"] as const,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/supplier-scoring/");
      if (error || !data) throw error ?? new Error("Pondération indisponible");
      return data;
    },
  });
}

export function useScoringPreview(comparisons: Comparisons | null) {
  return useQuery({
    queryKey: [...purchasingKeys.all, "scoring-preview", comparisons] as const,
    queryFn: async () => {
      const { data, error } = await api.POST("/api/v1/supplier-scoring/preview/", {
        body: { comparisons: comparisons ?? {} },
      });
      if (error || !data) throw error ?? new Error("Aperçu indisponible");
      return data;
    },
    enabled: comparisons !== null,
    placeholderData: keepPreviousData,
  });
}

export function useSaveScoring() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (comparisons: Comparisons) => {
      const { data, error } = await api.PUT("/api/v1/supplier-scoring/", {
        body: { comparisons },
      });
      if (error || !data) throw error ?? new Error("Pondération refusée");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: purchasingKeys.all }),
  });
}

export function useItemRanking(itemId: string) {
  return useQuery({
    queryKey: [...purchasingKeys.all, "item-ranking", itemId] as const,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/items/{item_pk}/supplier-ranking/", {
        params: { path: { item_pk: itemId } },
      });
      if (error || !data) throw error ?? new Error("Classement indisponible");
      return data;
    },
  });
}

export function useMakeMain() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (supplierItemId: string) => {
      const { data, error } = await api.POST("/api/v1/supplier-items/{id}/make-main/", {
        params: { path: { id: supplierItemId } },
      });
      if (error || !data) throw error ?? new Error("Fournisseur principal non changé");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: purchasingKeys.all }),
  });
}

export type RankingParams = { page?: number; search?: string; mismatch?: boolean };

export function useSupplierRankings(params: RankingParams) {
  return useQuery({
    queryKey: [...purchasingKeys.all, "rankings", params] as const,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/supplier-rankings/", {
        params: {
          query: {
            page: params.page,
            search: params.search || undefined,
            mismatch: params.mismatch || undefined,
          },
        },
      });
      if (error || !data) throw error ?? new Error("Classements indisponibles");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}
