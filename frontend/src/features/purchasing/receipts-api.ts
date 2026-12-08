import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { purchasingKeys } from "./api";

export type Receipt = components["schemas"]["Receipt"];
export type ReceiptInput = components["schemas"]["OrderReceiveRequest"];
export type ReceiptLineInput = components["schemas"]["OrderReceiveLineRequest"];
export type NonConformity = components["schemas"]["NonConformity"];
export type NonConformityType = components["schemas"]["NonConformityTypeEnum"];
export type NonConformityStatus = components["schemas"]["NonConformityStatusEnum"];
export type Resolution = components["schemas"]["NonConformityResolutionEnum"];

export const NC_TYPES: NonConformityType[] = [
  "QUANTITY",
  "QUALITY",
  "WRONG_ITEM",
  "DAMAGED",
  "DOCUMENTATION",
];
export const RESOLUTIONS: Resolution[] = ["CREDIT_NOTE", "REPLACEMENT", "ACCEPTED_WITH_DEROGATION"];

const invalidate = (queryClient: ReturnType<typeof useQueryClient>) =>
  queryClient.invalidateQueries({ queryKey: purchasingKeys.all });

/* Réceptions d'un BC */

export function useOrderReceipts(orderId: string) {
  return useQuery({
    queryKey: [...purchasingKeys.all, "order-receipts", orderId] as const,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/purchase-orders/{order_pk}/receipts/", {
        params: { path: { order_pk: orderId } },
      });
      if (error || !data) throw error ?? new Error("Réceptions indisponibles");
      return data;
    },
  });
}

export function useReceive(orderId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: ReceiptInput) => {
      const { data, error } = await api.POST("/api/v1/purchase-orders/{order_pk}/receipts/", {
        params: { path: { order_pk: orderId } },
        body,
      });
      if (error || !data) throw error ?? new Error("Réception refusée");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries(),
  });
}

/* Toutes les réceptions (espace du magasinier) */

export type ReceiptParams = { page?: number; supplier?: string; from?: string; search?: string };

export function useReceipts(params: ReceiptParams) {
  return useQuery({
    queryKey: [...purchasingKeys.all, "receipts", params] as const,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/receipts/", {
        params: {
          query: {
            page: params.page,
            supplier: params.supplier || undefined,
            received_from: params.from || undefined,
            search: params.search || undefined,
          },
        },
      });
      if (error || !data) throw error ?? new Error("Réceptions indisponibles");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

/* Non-conformités */

export type NonConformityParams = {
  page?: number;
  status?: NonConformityStatus | "";
  nc_type?: NonConformityType | "";
  search?: string;
};

export function useNonConformities(params: NonConformityParams) {
  return useQuery({
    queryKey: [...purchasingKeys.all, "nonconformities", params] as const,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/non-conformities/", {
        params: {
          query: {
            page: params.page,
            status: params.status || undefined,
            nc_type: params.nc_type || undefined,
            search: params.search || undefined,
          },
        },
      });
      if (error || !data) throw error ?? new Error("Non-conformités indisponibles");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

export function useNonConformity(id: string) {
  return useQuery({
    queryKey: [...purchasingKeys.all, "nonconformity", id] as const,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/non-conformities/{id}/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Non-conformité indisponible");
      return data;
    },
  });
}

export function useDeclareNonConformity() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: components["schemas"]["NonConformityDeclareRequest"]) => {
      const { data, error } = await api.POST("/api/v1/non-conformities/", { body });
      if (error || !data) throw error ?? new Error("Non-conformité non déclarée");
      return data;
    },
    onSuccess: () => invalidate(queryClient),
  });
}

export function useNonConformityAction(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (
      action:
        | { kind: "claim" }
        | { kind: "return"; return_ref: string }
        | { kind: "close"; resolution: Resolution; comment: string },
    ) => {
      const path = { params: { path: { id } } };
      const { data, error } =
        action.kind === "claim"
          ? await api.POST("/api/v1/non-conformities/{id}/claim/", path)
          : action.kind === "return"
            ? await api.POST("/api/v1/non-conformities/{id}/return/", {
                ...path,
                body: { return_ref: action.return_ref },
              })
            : await api.POST("/api/v1/non-conformities/{id}/close/", {
                ...path,
                body: { resolution: action.resolution, comment: action.comment },
              });
      if (error || !data) throw error ?? new Error("Action refusée");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries(),
  });
}
