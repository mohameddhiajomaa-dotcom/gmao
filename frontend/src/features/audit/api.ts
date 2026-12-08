import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type AuditEntry = components["schemas"]["AuditLogEntry"];
export type AuditAction = AuditEntry["action"];
export type AuditFilters = {
  page: number;
  action?: AuditAction;
  dateFrom?: string;
  dateTo?: string;
};

export function useAuditLog(filters: AuditFilters) {
  return useQuery({
    queryKey: ["audit-log", filters],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/audit-log/", {
        params: {
          query: {
            page: filters.page,
            action: filters.action,
            date_from: filters.dateFrom || undefined,
            date_to: filters.dateTo || undefined,
          },
        },
      });
      if (error || !data) throw error ?? new Error("Journal indisponible");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

/** Ressources dont la fiche affiche un historique (`GET /<ressource>/{id}/history/`). */
const HISTORY = {
  companies: (id: string, page: number) =>
    api.GET("/api/v1/companies/{id}/history/", { params: { path: { id }, query: { page } } }),
  sites: (id: string, page: number) =>
    api.GET("/api/v1/sites/{id}/history/", { params: { path: { id }, query: { page } } }),
  users: (id: string, page: number) =>
    api.GET("/api/v1/users/{id}/history/", { params: { path: { id }, query: { page } } }),
  locations: (id: string, page: number) =>
    api.GET("/api/v1/locations/{id}/history/", { params: { path: { id }, query: { page } } }),
  "asset-classes": (id: string, page: number) =>
    api.GET("/api/v1/asset-classes/{id}/history/", { params: { path: { id }, query: { page } } }),
  assets: (id: string, page: number) =>
    api.GET("/api/v1/assets/{id}/history/", { params: { path: { id }, query: { page } } }),
  "machine-templates": (id: string, page: number) =>
    api.GET("/api/v1/machine-templates/{id}/history/", {
      params: { path: { id }, query: { page } },
    }),
  "item-categories": (id: string, page: number) =>
    api.GET("/api/v1/item-categories/{id}/history/", {
      params: { path: { id }, query: { page } },
    }),
  items: (id: string, page: number) =>
    api.GET("/api/v1/items/{id}/history/", { params: { path: { id }, query: { page } } }),
  employees: (id: string, page: number) =>
    api.GET("/api/v1/employees/{id}/history/", { params: { path: { id }, query: { page } } }),
  "work-orders": (id: string, page: number) =>
    api.GET("/api/v1/work-orders/{id}/history/", { params: { path: { id }, query: { page } } }),
  "purchase-requests": (id: string, page: number) =>
    api.GET("/api/v1/purchase-requests/{id}/history/", {
      params: { path: { id }, query: { page } },
    }),
  "purchase-orders": (id: string, page: number) =>
    api.GET("/api/v1/purchase-orders/{id}/history/", {
      params: { path: { id }, query: { page } },
    }),
  "non-conformities": (id: string, page: number) =>
    api.GET("/api/v1/non-conformities/{id}/history/", {
      params: { path: { id }, query: { page } },
    }),
  fmeas: (id: string, page: number) =>
    api.GET("/api/v1/fmeas/{id}/history/", { params: { path: { id }, query: { page } } }),
  rfqs: (id: string, page: number) =>
    api.GET("/api/v1/rfqs/{id}/history/", { params: { path: { id }, query: { page } } }),
};

export type HistoryResource = keyof typeof HISTORY;

export function useHistory(resource: HistoryResource, id: string, page: number) {
  return useQuery({
    queryKey: ["history", resource, id, page],
    queryFn: async () => {
      const { data, error } = await HISTORY[resource](id, page);
      if (error || !data) throw error ?? new Error("Historique indisponible");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}
