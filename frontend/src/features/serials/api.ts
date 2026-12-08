import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { postForFile } from "@/lib/api/files";
import type { components } from "@/lib/api/schema";
import { itemsKeys } from "@/features/items/api";

export type SerialUnit = components["schemas"]["SerialUnit"];
export type SerialUnitEvent = components["schemas"]["SerialUnitEvent"];
export type UnitMounting = components["schemas"]["UnitMounting"];
export type SerialState = components["schemas"]["SerialStateEnum"];

export const SERIAL_STATES: SerialState[] = [
  "IN_STOCK",
  "MOUNTED",
  "REMOVED",
  "IN_REPAIR",
  "MISSING",
  "RETURNED",
  "SCRAPPED",
];

export type SerialUnitParams = {
  item?: string;
  warehouse?: string;
  site?: string;
  machine?: string;
  state?: SerialState[];
  search?: string;
  page?: number;
  pageSize?: number;
};

export const serialKeys = {
  all: ["serial-units"] as const,
  list: (params: SerialUnitParams) => ["serial-units", "list", params] as const,
  detail: (id: string) => ["serial-units", "detail", id] as const,
  events: (id: string) => ["serial-units", "events", id] as const,
  mountings: (id: string) => ["serial-units", "mountings", id] as const,
};

export function useSerialUnits(params: SerialUnitParams, enabled = true) {
  return useQuery({
    queryKey: serialKeys.list(params),
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/serial-units/", {
        params: {
          query: {
            item: params.item,
            warehouse: params.warehouse,
            site: params.site,
            machine: params.machine,
            state: params.state,
            search: params.search || undefined,
            page: params.page,
            page_size: params.pageSize ?? 100,
          },
        },
      });
      if (error || !data) throw error ?? new Error("Unités indisponibles");
      return data;
    },
  });
}

export function useSerialUnit(id: string) {
  return useQuery({
    queryKey: serialKeys.detail(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/serial-units/{id}/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Unité indisponible");
      return data;
    },
  });
}

export function useSerialUnitEvents(id: string) {
  return useQuery({
    queryKey: serialKeys.events(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/serial-units/{id}/events/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Journal indisponible");
      return data;
    },
  });
}

export function useSerialUnitMountings(id: string) {
  return useQuery({
    queryKey: serialKeys.mountings(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/serial-units/{id}/mountings/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Poses indisponibles");
      return data;
    },
  });
}

export function useUpdateSerialUnit(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: { warranty_end?: string | null; notes?: string }) => {
      const { data, error } = await api.PATCH("/api/v1/serial-units/{id}/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Unité non enregistrée");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: serialKeys.all }),
  });
}

export function useConvertToSerial(itemId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (numbers: Record<string, string[]>) => {
      const { data, error } = await api.POST("/api/v1/items/{id}/convert-to-serial/", {
        params: { path: { id: itemId } },
        body: { numbers },
      });
      if (error || !data) throw error ?? new Error("Passage non effectué");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries(),
  });
}

export function useDeclareMountedUnit(componentId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: components["schemas"]["DeclareMountedUnitRequest"]) => {
      const { data, error } = await api.POST("/api/v1/assets/{id}/mounted-unit/", {
        params: { path: { id: componentId } },
        body,
      });
      if (error || !data) throw error ?? new Error("Unité non déclarée");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries(),
  });
}

/** Planche d'étiquettes PDF (QR « SN:article:n° ») des unités choisies. */
export function downloadUnitLabels(units: string[]) {
  return postForFile("/api/v1/serial-units/labels/", { units }, "unites.pdf");
}

/** Découpe une saisie (virgules, points-virgules, espaces, retours à la ligne) en n° majuscules. */
export function splitSerials(text: string): string[] {
  return text
    .split(/[,;\s]+/)
    .map((part) => part.trim().toUpperCase())
    .filter(Boolean);
}

/** Traçabilité d'un article (« SERIAL » : suivi par n° de série), cache partagé avec la fiche. */
export function useItemTracking(itemId?: string | null) {
  const { data } = useQuery({
    queryKey: itemsKeys.detail(itemId ?? ""),
    enabled: Boolean(itemId),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/items/{id}/", {
        params: { path: { id: itemId as string } },
      });
      if (error || !data) throw error ?? new Error("Article indisponible");
      return data;
    },
  });
  return data?.tracking;
}

/** Nombre d'unités par état (page « Rotables »). */
export function useSerialSummary(params: { site?: string; item?: string; search?: string }) {
  return useQuery({
    queryKey: [...serialKeys.all, "summary", params],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/serial-units/summary/", {
        params: {
          query: {
            site: params.site || undefined,
            item: params.item || undefined,
            search: params.search || undefined,
          },
        },
      });
      if (error || !data) throw error ?? new Error("Résumé indisponible");
      return data;
    },
  });
}
