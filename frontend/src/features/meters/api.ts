import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type Meter = components["schemas"]["Meter"];
export type MeterInput = components["schemas"]["MeterRequest"];
export type MeterReading = components["schemas"]["MeterReading"];
export type MeterReadingInput = components["schemas"]["MeterReadingRequest"];
export type ComponentLife = components["schemas"]["ComponentLife"];

const key = ["assets", "meters"] as const;

export function useMeters(asset: string) {
  return useQuery({
    queryKey: [...key, asset],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/meters/", {
        params: { query: { asset, page_size: 100 } },
      });
      if (error || !data) throw error ?? new Error("Compteurs indisponibles");
      return data.results;
    },
  });
}

export function useReadings(meter: string | null) {
  return useQuery({
    queryKey: [...key, "readings", meter],
    enabled: Boolean(meter),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/meters/{id}/readings/", {
        params: { path: { id: meter as string } },
      });
      if (error || !data) throw error ?? new Error("Relevés indisponibles");
      return data;
    },
  });
}

export function useComponentLife(asset: string, enabled: boolean) {
  return useQuery({
    queryKey: [...key, "component-life", asset],
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/assets/{id}/component-life/", {
        params: { path: { id: asset } },
      });
      if (error || !data) throw error ?? new Error("Durée de vie indisponible");
      return data;
    },
  });
}

export function useSaveMeter() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: MeterInput) => {
      const { data, error } = await api.POST("/api/v1/meters/", { body });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: key }),
  });
}

export function useAddReading(meter: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: MeterReadingInput) => {
      const { data, error } = await api.POST("/api/v1/meters/{id}/readings/", {
        params: { path: { id: meter } },
        body,
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: key }),
  });
}
