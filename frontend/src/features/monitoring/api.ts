import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { uploadForm } from "@/lib/api/files";
import type { components } from "@/lib/api/schema";

/** Surveillance : points de mesure, relevés, courbes, alertes (lot 27.1, E82). */
export type MeasurementPoint = components["schemas"]["MeasurementPoint"];
export type MeasurementPointInput = components["schemas"]["MeasurementPointRequest"];
export type MeasurementAlert = components["schemas"]["MeasurementAlert"];
export type Series = components["schemas"]["MeasurementSeries"];
export type ImportReport = components["schemas"]["MeasurementImportReport"];

const KEY = ["monitoring"] as const;

export function useMeasurementPoints(filters: { asset?: string; site?: string }, enabled = true) {
  return useQuery({
    queryKey: [...KEY, "points", filters],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/measurement-points/", {
        params: { query: { ...filters, page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("Points indisponibles");
      return data.results;
    },
    enabled,
  });
}

export function useSeries(pointId: string | undefined, days: number) {
  return useQuery({
    queryKey: [...KEY, "series", pointId, days],
    queryFn: async () => {
      const to = new Date();
      const from = new Date(to.getTime() - days * 86_400_000);
      const { data, error } = await api.GET("/api/v1/measurement-points/{id}/series/", {
        params: {
          path: { id: pointId! },
          query: { from: from.toISOString(), to: to.toISOString() },
        },
      });
      if (error || !data) throw error ?? new Error("Courbe indisponible");
      return data;
    },
    enabled: Boolean(pointId),
    placeholderData: keepPreviousData,
  });
}

export function useSavePoint() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, values }: { id?: string; values: MeasurementPointInput }) => {
      const { data, error } = id
        ? await api.PATCH("/api/v1/measurement-points/{id}/", {
            params: { path: { id } },
            body: values,
          })
        : await api.POST("/api/v1/measurement-points/", { body: values });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: KEY }),
  });
}

export function useRecordMeasurement() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ pointId, value }: { pointId: string; value: string }) => {
      const { data, error } = await api.POST("/api/v1/measurement-points/{id}/measurements/", {
        params: { path: { id: pointId } },
        body: { value },
      });
      if (error || !data) throw error ?? new Error("Relevé refusé");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: KEY }),
  });
}

export function useRecordRound() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: { site: string; rows: { point: string; value: string }[] }) => {
      const { data, error } = await api.POST("/api/v1/measurements/round/", { body });
      if (error || !data) throw error ?? new Error("Tournée refusée");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: KEY }),
  });
}

export function useImportMeasurements() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ site, file }: { site: string; file: File }) =>
      uploadForm<ImportReport>("/api/v1/measurements/import/", { site, file }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: KEY }),
  });
}

export type AlertFilter = "open" | "ACKNOWLEDGED" | "CLOSED";

export function useAlerts(filter: AlertFilter) {
  return useQuery({
    queryKey: [...KEY, "alerts", filter],
    queryFn: async () => {
      const query =
        filter === "open" ? { open: "true", page_size: 100 } : { status: filter, page_size: 100 };
      const { data, error } = await api.GET("/api/v1/measurement-alerts/", {
        params: { query: query as never },
      });
      if (error || !data) throw error ?? new Error("Alertes indisponibles");
      return data.results;
    },
  });
}

/** Nombre d'alertes non closes d'une machine (bandeau de la fiche, refonte 1). */
export function useOpenAlertCount(assetId: string, enabled: boolean) {
  return useQuery({
    queryKey: [...KEY, "alerts", "count", assetId],
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/measurement-alerts/", {
        params: { query: { asset: assetId, open: "true", page_size: 1 } as never },
      });
      if (error || !data) throw error ?? new Error("Alertes indisponibles");
      return data.count;
    },
  });
}

export function useAlertAction() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, close }: { id: string; close?: string }) => {
      const { data, error } =
        close === undefined
          ? await api.POST("/api/v1/measurement-alerts/{id}/acknowledge/", {
              params: { path: { id } },
            })
          : await api.POST("/api/v1/measurement-alerts/{id}/close/", {
              params: { path: { id } },
              body: { comment: close },
            });
      if (error || !data) throw error ?? new Error("Action refusée");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: KEY }),
  });
}

/** Valeur décimale de l'API (« 8.2000 ») en français (« 8,2 »). */
export function formatValue(value: string | null | undefined, language: string): string {
  if (value == null || value === "") return "—";
  return new Intl.NumberFormat(language, { maximumFractionDigits: 4 }).format(Number(value));
}
