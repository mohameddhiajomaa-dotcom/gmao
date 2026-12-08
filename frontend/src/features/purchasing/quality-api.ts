import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { purchasingKeys } from "./api";

export type OrderQuality = components["schemas"]["OrderQuality"];
export type QualityRow = components["schemas"]["QualityRow"];
export type SupplierQuality = components["schemas"]["SupplierQuality"];
export type ItemPurchaseHistory = components["schemas"]["ItemPurchaseHistory"];
export type PurchaseHistoryLine = components["schemas"]["PurchaseHistoryLine"];
export type SupplierSummary = components["schemas"]["SupplierSummary"];
export type SupplierEvaluationRow = components["schemas"]["SupplierEvaluationRow"];

export type Period = { from?: string; to?: string };

export function useOrderQuality(orderId: string) {
  return useQuery({
    queryKey: [...purchasingKeys.all, "order-quality", orderId] as const,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/purchase-orders/{id}/quality/", {
        params: { path: { id: orderId } },
      });
      if (error || !data) throw error ?? new Error("Qualité indisponible");
      return data;
    },
  });
}

export function useSupplierQuality(companyId: string, period: Period) {
  return useQuery({
    queryKey: [...purchasingKeys.all, "supplier-quality", companyId, period] as const,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/companies/{company_pk}/supplier-quality/", {
        params: {
          path: { company_pk: companyId },
          query: { from: period.from || undefined, to: period.to || undefined },
        },
      });
      if (error || !data) throw error ?? new Error("Évaluation indisponible");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

export function useSupplierEvaluation(period: Period, enabled = true) {
  return useQuery({
    queryKey: [...purchasingKeys.all, "supplier-evaluation", period] as const,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/supplier-evaluation/", {
        params: { query: { from: period.from || undefined, to: period.to || undefined } },
      });
      if (error || !data) throw error ?? new Error("Classement indisponible");
      return data;
    },
    enabled,
    placeholderData: keepPreviousData,
  });
}

export type HistoryParams = Period & { supplier?: string; page?: number };

export function useItemPurchaseHistory(itemId: string, params: HistoryParams) {
  return useQuery({
    queryKey: [...purchasingKeys.all, "item-history", itemId, params] as const,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/items/{item_pk}/purchase-history/", {
        params: {
          path: { item_pk: itemId },
          query: {
            supplier: params.supplier || undefined,
            page: params.page,
            from: params.from || undefined,
            to: params.to || undefined,
          },
        },
      });
      if (error || !data) throw error ?? new Error("Historique indisponible");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}
