import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

/** Rapports PDF et Excel (lot 25.2, E80). */
export type Report = components["schemas"]["Report"];
export type ReportExport = components["schemas"]["ReportExport"];

export function useReports() {
  return useQuery({
    queryKey: ["reports", "catalogue"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/reports/");
      if (error || !data) throw error ?? new Error("Rapports indisponibles");
      return data;
    },
  });
}

export function useReportExports() {
  return useQuery({
    queryKey: ["reports", "exports"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/report-exports/", {
        params: { query: { page_size: 30 } },
      });
      if (error || !data) throw error ?? new Error("Rapports indisponibles");
      return data.results;
    },
    // Tant qu'un rapport est en préparation, la liste se rafraîchit seule.
    refetchInterval: (query) =>
      (query.state.data ?? []).some((row) => row.status === "PENDING" || row.status === "RUNNING")
        ? 3000
        : false,
  });
}

export function useRequestExport() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      code,
      format,
      params,
    }: {
      code: string;
      format: "PDF" | "XLSX";
      params: Record<string, string>;
    }) => {
      const { data, error } = await api.POST("/api/v1/reports/{code}/export/", {
        params: { path: { code } },
        body: { format, params },
      });
      if (error || !data) throw error ?? new Error("Demande refusée");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["reports", "exports"] }),
  });
}
