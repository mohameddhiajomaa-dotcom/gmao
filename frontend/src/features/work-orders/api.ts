import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type WorkOrder = components["schemas"]["WorkOrder"];
export type WorkOrderInput = components["schemas"]["WorkOrderRequest"];
export type WorkOrderUpdate = components["schemas"]["PatchedWorkOrderRequest"];
export type BaseState = components["schemas"]["BaseStateEnum"];
export type LookupValue = components["schemas"]["LookupValue"];
export type WorkOrderStatus = components["schemas"]["WorkOrderStatus"];

export type WorkOrderListParams = {
  page?: number;
  /** Filtre sur mesure (bloc 6.3) : arbre JSON. */
  where?: string;
  pageSize?: number;
  search?: string;
  site?: string;
  asset?: string;
  ordering?: string;
  status?: string;
  woType?: string;
  priority?: number;
  team?: string;
  employee?: string;
  mine?: boolean;
  open?: boolean;
  /** OT clôturés ou annulés (`open=false`). */
  closed?: boolean;
  overdue?: boolean;
  parent?: string;
};

export const workOrdersKeys = {
  all: ["work-orders"] as const,
  list: (params: WorkOrderListParams) => ["work-orders", "list", params] as const,
  detail: (id: string) => ["work-orders", "detail", id] as const,
};

/** Paramètres de la liste, communs à l'affichage et à l'export. */
export function listQuery(params: WorkOrderListParams) {
  return {
    page: params.page,
    where: params.where,
    page_size: params.pageSize,
    search: params.search || undefined,
    site: params.site,
    asset: params.asset,
    ordering: params.ordering,
    status: params.status,
    wo_type: params.woType,
    priority: params.priority,
    team: params.team,
    employee: params.employee,
    mine: params.mine || undefined,
    open: params.closed ? false : params.open || undefined,
    overdue: params.overdue || undefined,
    parent: params.parent,
  };
}

export function useWorkOrders(params: WorkOrderListParams, enabled = true) {
  return useQuery({
    queryKey: workOrdersKeys.list(params),
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/work-orders/", {
        params: { query: listQuery(params) },
      });
      if (error || !data) throw error ?? new Error("OT indisponibles");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

export function useWorkOrder(id: string) {
  return useQuery({
    queryKey: workOrdersKeys.detail(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/work-orders/{id}/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("OT introuvable");
      return data;
    },
  });
}

export function useCreateWorkOrder() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: WorkOrderInput) => {
      const { data, error } = await api.POST("/api/v1/work-orders/", { body });
      if (error || !data) throw error ?? new Error("Création impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: workOrdersKeys.all }),
  });
}

/** Statuts du workflow (filtres, frise, administration). */
export function useStatuses() {
  return useQuery({
    queryKey: ["work-order-statuses"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/work-order-statuses/", {
        params: { query: { page_size: 100 } },
      });
      if (error || !data) throw error ?? new Error("Statuts indisponibles");
      return data.results;
    },
    staleTime: 5 * 60_000,
  });
}

/** Valeurs actives d'une liste paramétrable (types d'OT, outillage, EPI…). */
export function useLookupOptions(
  domain:
    | "wo_type"
    | "tool"
    | "ppe"
    | "priority"
    | "removal_reason"
    | "symptom"
    | "hazard"
    | "measure_type",
) {
  return useQuery({
    queryKey: ["lookups", "options", domain],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/lookups/", {
        params: { query: { domain, page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("Valeurs indisponibles");
      return data.results.filter((value) => value.is_active !== false);
    },
    staleTime: 5 * 60_000,
  });
}

/** Échéance dépassée d'un OT encore ouvert. */
export function isOverdue(workOrder: Pick<WorkOrder, "due_date" | "base_state">): boolean {
  if (!workOrder.due_date) return false;
  if (["CLOSED", "CANCELLED", "COMPLETED"].includes(workOrder.base_state)) return false;
  return new Date(workOrder.due_date).getTime() < Date.now();
}
