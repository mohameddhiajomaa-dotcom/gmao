import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type SupplierItem = components["schemas"]["SupplierItem"];
export type SupplierItemInput = components["schemas"]["SupplierItemRequest"];
export type PriceHistory = components["schemas"]["PriceHistory"];
export type Contract = components["schemas"]["Contract"];
export type ContractInput = components["schemas"]["ContractRequest"];
export type ContractType = components["schemas"]["PurchaseContractTypeEnum"];

export const purchasingKeys = {
  all: ["purchasing"] as const,
  conditions: (params: ConditionParams) => ["purchasing", "conditions", params] as const,
  prices: (id: string) => ["purchasing", "prices", id] as const,
  contracts: (params: ContractParams) => ["purchasing", "contracts", params] as const,
};

/* Conditions d'achat (fournisseurs et prix d'un article) */

export type ConditionParams = { item?: string; supplier?: string };

export function useSupplierItems(params: ConditionParams) {
  return useQuery({
    queryKey: purchasingKeys.conditions(params),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/supplier-items/", {
        params: { query: { item: params.item, supplier: params.supplier, page_size: 100 } },
      });
      if (error || !data) throw error ?? new Error("Conditions d'achat indisponibles");
      return [...data.results].sort(
        (a, b) =>
          Number(b.is_main) - Number(a.is_main) ||
          (a.preference_rank ?? 9) - (b.preference_rank ?? 9),
      );
    },
  });
}

export function useSaveSupplierItem() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, body }: { id?: string; body: SupplierItemInput }) => {
      const { data, error } = id
        ? await api.PATCH("/api/v1/supplier-items/{id}/", { params: { path: { id } }, body })
        : await api.POST("/api/v1/supplier-items/", { body });
      if (error || !data) throw error ?? new Error("Condition non enregistrée");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: purchasingKeys.all }),
  });
}

export function useDeleteSupplierItem() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/supplier-items/{id}/", {
        params: { path: { id } },
      });
      if (error) throw error;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: purchasingKeys.all }),
  });
}

export function usePriceHistory(id: string | null) {
  return useQuery({
    queryKey: purchasingKeys.prices(id ?? ""),
    enabled: Boolean(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/supplier-items/{id}/price-history/", {
        params: { path: { id: id as string } },
      });
      if (error || !data) throw error ?? new Error("Historique des prix indisponible");
      return data;
    },
  });
}

/* Contrats et garanties */

export type ContractParams = {
  page?: number;
  search?: string;
  contractType?: ContractType | "";
  company?: string;
  asset?: string;
  expiringWithin?: number;
};

export function useContracts(params: ContractParams) {
  return useQuery({
    queryKey: purchasingKeys.contracts(params),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/contracts/", {
        params: {
          query: {
            page: params.page,
            search: params.search || undefined,
            contract_type: params.contractType || undefined,
            company: params.company || undefined,
            asset: params.asset || undefined,
            expiring_within: params.expiringWithin,
          },
        },
      });
      if (error || !data) throw error ?? new Error("Contrats indisponibles");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

export function useSaveContract() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, body }: { id?: string; body: ContractInput }) => {
      const { data, error } = id
        ? await api.PATCH("/api/v1/contracts/{id}/", { params: { path: { id } }, body })
        : await api.POST("/api/v1/contracts/", { body });
      if (error || !data) throw error ?? new Error("Contrat non enregistré");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: purchasingKeys.all }),
  });
}

export function useDeleteContract() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/contracts/{id}/", { params: { path: { id } } });
      if (error) throw error;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: purchasingKeys.all }),
  });
}

/** Un contrat entre dans son préavis : échéance proche (badge). */
export function isExpiringSoon(contract: Pick<Contract, "days_left" | "notice_days">): boolean {
  const left = contract.days_left;
  return left !== null && left !== undefined && left >= 0 && left <= (contract.notice_days ?? 30);
}

/* Demandes d'achat */

export type PurchaseRequest = components["schemas"]["PurchaseRequest"];
export type PurchaseRequestInput = components["schemas"]["PurchaseRequestRequest"];
export type PurchaseRequestLineInput = components["schemas"]["PurchaseRequestLineRequest"];
export type PurchaseRequestStatus = components["schemas"]["PurchaseRequestStatusEnum"];
export type RequestOrigin = components["schemas"]["RequestOriginEnum"];
export type RequestAction = "submit" | "approve" | "reject" | "back-to-draft" | "cancel";

export type RequestParams = {
  page?: number;
  pageSize?: number;
  status?: PurchaseRequestStatus | "";
  origin?: RequestOrigin | "";
  toApprove?: boolean;
  search?: string;
};

export function usePurchaseRequests(params: RequestParams) {
  return useQuery({
    queryKey: [...purchasingKeys.all, "requests", params] as const,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/purchase-requests/", {
        params: {
          query: {
            page: params.page,
            page_size: params.pageSize,
            status: params.status || undefined,
            origin: params.origin || undefined,
            to_approve: params.toApprove || undefined,
            search: params.search || undefined,
          },
        },
      });
      if (error || !data) throw error ?? new Error("Demandes d'achat indisponibles");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

export function usePurchaseRequest(id: string) {
  return useQuery({
    queryKey: [...purchasingKeys.all, "request", id] as const,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/purchase-requests/{id}/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Demande d'achat indisponible");
      return data;
    },
  });
}

export function useSavePurchaseRequest() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, body }: { id?: string; body: PurchaseRequestInput }) => {
      const { data, error } = id
        ? await api.PATCH("/api/v1/purchase-requests/{id}/", { params: { path: { id } }, body })
        : await api.POST("/api/v1/purchase-requests/", { body });
      if (error || !data) throw error ?? new Error("Demande non enregistrée");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: purchasingKeys.all }),
  });
}

export function useRequestAction(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ action, comment }: { action: RequestAction; comment?: string }) => {
      const path = { params: { path: { id } } };
      const body = { comment: comment ?? "" };
      const { data, error } =
        action === "submit"
          ? await api.POST("/api/v1/purchase-requests/{id}/submit/", path)
          : action === "approve"
            ? await api.POST("/api/v1/purchase-requests/{id}/approve/", { ...path, body })
            : action === "reject"
              ? await api.POST("/api/v1/purchase-requests/{id}/reject/", { ...path, body })
              : action === "back-to-draft"
                ? await api.POST("/api/v1/purchase-requests/{id}/back-to-draft/", path)
                : await api.POST("/api/v1/purchase-requests/{id}/cancel/", path);
      if (error || !data) throw error ?? new Error("Action refusée");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: purchasingKeys.all }),
  });
}

/* Bons de commande */

export type PurchaseOrder = components["schemas"]["PurchaseOrder"];
export type PurchaseOrderLine = components["schemas"]["PurchaseOrderLine"];
export type PurchaseOrderStatus = components["schemas"]["PurchaseOrderStatusEnum"];
export type PurchaseOrderInput = components["schemas"]["PatchedPurchaseOrderRequest"];
export type PurchaseOrderLineInput = components["schemas"]["PatchedPurchaseOrderLineRequest"];
export type OrderAction = "send" | "cancel" | "close";

export type OrderParams = { page?: number; status?: PurchaseOrderStatus | ""; search?: string };

export function usePurchaseOrders(params: OrderParams) {
  return useQuery({
    queryKey: [...purchasingKeys.all, "orders", params] as const,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/purchase-orders/", {
        params: {
          query: {
            page: params.page,
            status: params.status || undefined,
            search: params.search || undefined,
          },
        },
      });
      if (error || !data) throw error ?? new Error("Bons de commande indisponibles");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

export function usePurchaseOrder(id: string) {
  return useQuery({
    queryKey: [...purchasingKeys.all, "order", id] as const,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/purchase-orders/{id}/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Bon de commande indisponible");
      return data;
    },
  });
}

export function useCreateOrder() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: { line_ids: string[]; supplier: string }) => {
      const { data, error } = await api.POST("/api/v1/purchase-orders/from-requests/", { body });
      if (error || !data) throw error ?? new Error("Bon de commande non créé");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: purchasingKeys.all }),
  });
}

export function useUpdateOrder(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: PurchaseOrderInput) => {
      const { data, error } = await api.PATCH("/api/v1/purchase-orders/{id}/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Bon de commande non enregistré");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: purchasingKeys.all }),
  });
}

export function useOrderLine(orderId: string) {
  const queryClient = useQueryClient();
  const changed = () => queryClient.invalidateQueries({ queryKey: purchasingKeys.all });
  const update = useMutation({
    mutationFn: async ({ id, body }: { id: string; body: PurchaseOrderLineInput }) => {
      const { data, error } = await api.PATCH("/api/v1/purchase-orders/{order_pk}/lines/{id}/", {
        params: { path: { order_pk: orderId, id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Ligne non enregistrée");
      return data;
    },
    onSuccess: changed,
  });
  const remove = useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/purchase-orders/{order_pk}/lines/{id}/", {
        params: { path: { order_pk: orderId, id } },
      });
      if (error) throw error;
    },
    onSuccess: changed,
  });
  return { update, remove };
}

export function useOrderAction(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ action, reason }: { action: OrderAction; reason?: string }) => {
      const path = { params: { path: { id } } };
      const { data, error } =
        action === "send"
          ? await api.POST("/api/v1/purchase-orders/{id}/send/", path)
          : action === "close"
            ? await api.POST("/api/v1/purchase-orders/{id}/close/", path)
            : await api.POST("/api/v1/purchase-orders/{id}/cancel/", {
                ...path,
                body: { reason: reason ?? "" },
              });
      if (error || !data) throw error ?? new Error("Action refusée");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: purchasingKeys.all }),
  });
}

/** Bon de commande en PDF : téléchargé avec le jeton, puis ouvert dans un nouvel onglet. */
export async function openPurchaseOrderPdf(id: string): Promise<void> {
  const { data, error } = await api.GET("/api/v1/purchase-orders/{id}/pdf/", {
    params: { path: { id } },
    parseAs: "blob",
  });
  if (error || !data) throw error ?? new Error("PDF indisponible");
  const url = URL.createObjectURL(data as Blob);
  window.open(url, "_blank", "noopener");
  window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

/* Demande d'achat depuis une pièce d'OT */

export function useRequestPurchase(workOrderId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (partId: string) => {
      const { data, error } = await api.POST(
        "/api/v1/work-orders/{work_order_pk}/parts/{id}/request-purchase/",
        { params: { path: { work_order_pk: workOrderId, id: partId } }, body: {} },
      );
      if (error || !data) throw error ?? new Error("Demande d'achat non créée");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries(),
  });
}
