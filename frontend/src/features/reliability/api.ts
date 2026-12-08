import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { downloadFile } from "@/lib/api/files";
import type { components } from "@/lib/api/schema";

/** AMDEC (lot 22.1, E77). */
export type Fmea = components["schemas"]["Fmea"];
export type FmeaLine = components["schemas"]["FmeaLine"];
export type FmeaStatus = components["schemas"]["FmeaStatusEnum"];
export type ActionStatus = components["schemas"]["FmeaActionStatusEnum"];
export type FmeaGrid = components["schemas"]["FmeaGrid"];
export type FmeaLineInput = components["schemas"]["FmeaLineInputRequest"];
export type FmeaConvertInput = components["schemas"]["FmeaConvertRequest"];
export type FmeaConvertResult = components["schemas"]["FmeaConvertResult"];
export type FailureMode = components["schemas"]["FailureMode"];
export type Band = "OK" | "WATCH" | "CRITICAL" | "";

export type FmeaParams = {
  asset?: string;
  includeComponents?: boolean;
  status?: FmeaStatus | "";
  generic?: boolean;
  overdueActions?: boolean;
  search?: string;
  page?: number;
};

export const fmeaKeys = {
  all: ["fmeas"] as const,
  list: (params: FmeaParams) => ["fmeas", "list", params] as const,
  detail: (id: string) => ["fmeas", "detail", id] as const,
  grid: ["fmea-grid"] as const,
  failureModes: (asset: string) => ["fmeas", "failure-modes", asset] as const,
};

export function useFmeas(params: FmeaParams, enabled = true) {
  return useQuery({
    queryKey: fmeaKeys.list(params),
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/fmeas/", {
        params: {
          query: {
            asset: params.asset,
            include_components: params.includeComponents || undefined,
            status: params.status || undefined,
            generic: params.generic,
            overdue_actions: params.overdueActions || undefined,
            search: params.search || undefined,
            page: params.page,
          },
        },
      });
      if (error || !data) throw error ?? new Error("AMDEC indisponibles");
      return data;
    },
  });
}

export function useFmea(id: string) {
  return useQuery({
    queryKey: fmeaKeys.detail(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/fmeas/{id}/", { params: { path: { id } } });
      if (error || !data) throw error ?? new Error("AMDEC indisponible");
      return data;
    },
  });
}

export function useFmeaGrid() {
  return useQuery({
    queryKey: fmeaKeys.grid,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/fmea-grid/");
      if (error || !data) throw error ?? new Error("Grille indisponible");
      return data;
    },
  });
}

export function useFailureModes(assetId: string, enabled = true) {
  return useQuery({
    queryKey: fmeaKeys.failureModes(assetId),
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/fmeas/failure-modes/", {
        params: { query: { asset: assetId } },
      });
      if (error || !data) throw error ?? new Error("Modes de défaillance indisponibles");
      return data;
    },
  });
}

function useFmeaMutation<TInput, TResult>(run: (input: TInput) => Promise<TResult>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSuccess: () => queryClient.invalidateQueries(),
  });
}

export function useSaveFmeaGrid() {
  return useFmeaMutation(async (body: FmeaGrid) => {
    const { data, error } = await api.PATCH("/api/v1/fmea-grid/", { body });
    if (error || !data) throw error ?? new Error("Grille refusée");
    return data;
  });
}

export function useCreateFmea() {
  return useFmeaMutation(
    async (body: {
      asset?: string | null;
      asset_class?: string | null;
      title: string;
      team?: string;
    }) => {
      const { data, error } = await api.POST("/api/v1/fmeas/", { body });
      if (error || !data) throw error ?? new Error("Création refusée");
      return data;
    },
  );
}

export function useFmeaActions(id: string) {
  const path = { params: { path: { id } } };
  return {
    update: useFmeaMutation(
      async (body: {
        title?: string;
        team?: string;
        notes?: string;
        analysed_on?: string | null;
      }) => {
        const { data, error } = await api.PATCH("/api/v1/fmeas/{id}/", { ...path, body });
        if (error || !data) throw error ?? new Error("Modification refusée");
        return data;
      },
    ),
    validate: useFmeaMutation(async () => {
      const { data, error } = await api.POST("/api/v1/fmeas/{id}/validate/", path);
      if (error || !data) throw error ?? new Error("Validation refusée");
      return data;
    }),
    newRevision: useFmeaMutation(async () => {
      const { data, error } = await api.POST("/api/v1/fmeas/{id}/new-revision/", path);
      if (error || !data) throw error ?? new Error("Révision refusée");
      return data;
    }),
    addLine: useFmeaMutation(async (body: FmeaLineInput) => {
      const { data, error } = await api.POST("/api/v1/fmeas/{id}/lines/", { ...path, body });
      if (error || !data) throw error ?? new Error("Ligne refusée");
      return data;
    }),
    updateLine: useFmeaMutation(
      async ({ lineId, body }: { lineId: string; body: FmeaLineInput }) => {
        const { data, error } = await api.PATCH("/api/v1/fmeas/{id}/lines/{line_id}/", {
          params: { path: { id, line_id: lineId } },
          body,
        });
        if (error || !data) throw error ?? new Error("Ligne refusée");
        return data;
      },
    ),
    deleteLine: useFmeaMutation(async (lineId: string) => {
      const { error } = await api.DELETE("/api/v1/fmeas/{id}/lines/{line_id}/", {
        params: { path: { id, line_id: lineId } },
      });
      if (error) throw error;
      return null;
    }),
    convert: useFmeaMutation(
      async ({ lineId, body }: { lineId: string; body: FmeaConvertInput }) => {
        const { data, error } = await api.POST(
          "/api/v1/fmeas/{id}/lines/{line_id}/create-pm-plan/",
          { params: { path: { id, line_id: lineId } }, body },
        );
        if (error || !data) throw error ?? new Error("Conversion refusée");
        return data;
      },
    ),
  };
}

export function downloadFmea(fmea: Pick<Fmea, "id" | "code" | "revision">) {
  return downloadFile(`/api/v1/fmeas/${fmea.id}/export/`, `${fmea.code}-rev${fmea.revision}.xlsx`);
}
