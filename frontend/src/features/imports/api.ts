import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { uploadForm } from "@/lib/api/files";
import type { components } from "@/lib/api/schema";

export type ImportJob = components["schemas"]["ImportJob"];
export type ImportResource = components["schemas"]["ImportResource"];

const RUNNING = new Set(["PENDING", "RUNNING"]);

export function useImportResources() {
  return useQuery({
    queryKey: ["imports", "resources"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/imports/resources/");
      if (error || !data) throw error ?? new Error("Imports indisponibles");
      return data;
    },
  });
}

export function useImportHistory() {
  return useQuery({
    queryKey: ["imports", "history"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/imports/", {
        params: { query: { page_size: 10 } },
      });
      if (error || !data) throw error ?? new Error("Historique indisponible");
      return data.results;
    },
  });
}

/** Suivi d'un import : interrogé toutes les 2 s tant qu'il n'est pas terminé. */
export function useImportJob(id: string | null) {
  return useQuery({
    queryKey: ["imports", "job", id],
    enabled: Boolean(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/imports/{id}/", {
        params: { path: { id: id as string } },
      });
      if (error || !data) throw error ?? new Error("Import indisponible");
      return data;
    },
    refetchInterval: (query) =>
      query.state.data && RUNNING.has(query.state.data.status) ? 2000 : false,
  });
}

export function useStartImport() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (fields: { resource: string; file: File }) =>
      uploadForm<ImportJob>("/api/v1/imports/", fields),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["imports", "history"] }),
  });
}
