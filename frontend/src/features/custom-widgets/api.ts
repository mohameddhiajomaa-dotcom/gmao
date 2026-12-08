import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type CustomWidget = components["schemas"]["CustomWidget"];
export type CustomWidgetInput = components["schemas"]["CustomWidgetRequest"];
export type CustomWidgetData = components["schemas"]["CustomWidgetData"];

const key = ["custom-widgets"] as const;
export const CUSTOM_PREFIX = "custom:";
/** Préfixe des requêtes de l'accueil (disposition et cartes). */
const DASHBOARD_KEY = ["dashboard"] as const;

/** Identifiant d'un widget sur mesure à partir de son code d'accueil (`custom:<id>`). */
export function customId(code: string): string | null {
  return code.startsWith(CUSTOM_PREFIX) ? code.slice(CUSTOM_PREFIX.length) : null;
}

export function useCustomWidgets() {
  return useQuery({
    queryKey: key,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/custom-widgets/", {
        params: { query: { page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("Widgets indisponibles");
      return data.results;
    },
  });
}

export function useCustomWidget(id: string | null) {
  return useQuery({
    queryKey: [...key, id],
    enabled: Boolean(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/custom-widgets/{id}/", {
        params: { path: { id: id as string } },
      });
      if (error || !data) throw error ?? new Error("Widget indisponible");
      return data;
    },
  });
}

export function useCustomWidgetData(id: string | null) {
  return useQuery({
    queryKey: [...key, id, "data"],
    enabled: Boolean(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/custom-widgets/{id}/data/", {
        params: { path: { id: id as string } },
      });
      if (error || !data) throw error ?? new Error("Données indisponibles");
      return data;
    },
  });
}

/** Aperçu de l'éditeur : la définition en cours, sans l'enregistrer. */
export function usePreview(body: CustomWidgetInput | null) {
  return useQuery({
    queryKey: [...key, "preview", body],
    enabled: Boolean(body),
    retry: false,
    queryFn: async () => {
      const { data, error } = await api.POST("/api/v1/custom-widgets/preview/", {
        body: body as CustomWidgetInput,
      });
      if (error || !data) throw error ?? new Error("Aperçu indisponible");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

export function useSaveCustomWidget() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, body }: { id?: string; body: CustomWidgetInput }) => {
      const { data, error } = id
        ? await api.PATCH("/api/v1/custom-widgets/{id}/", { params: { path: { id } }, body })
        : await api.POST("/api/v1/custom-widgets/", { body });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: key });
      void queryClient.invalidateQueries({ queryKey: DASHBOARD_KEY });
    },
  });
}

export function useDeleteCustomWidget() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/custom-widgets/{id}/", {
        params: { path: { id } },
      });
      if (error) throw error;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: key });
      void queryClient.invalidateQueries({ queryKey: DASHBOARD_KEY });
    },
  });
}
