import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { stockKeys } from "./api";

export type StockCount = components["schemas"]["StockCount"];
export type StockCountDetail = components["schemas"]["StockCountDetail"];
export type StockCountLine = components["schemas"]["StockCountLine"];
export type StockCountMode = components["schemas"]["StockCountModeEnum"];
export type StockCountStatus = components["schemas"]["StockCountStatusEnum"];
export type StockCountInput = components["schemas"]["StockCountCreateRequest"];
export type CountSelection = components["schemas"]["SelectionRequest"];
export type CountDue = components["schemas"]["CountDue"];
export type CountPreview = components["schemas"]["Preview"];

export const countKeys = {
  all: ["stock-counts"] as const,
  due: () => ["stock-counts", "due"] as const,
  list: (params: CountParams) => ["stock-counts", "list", params] as const,
  detail: (id: string) => ["stock-counts", "detail", id] as const,
  preview: (body: StockCountInput) => ["stock-counts", "preview", body] as const,
};

export type CountParams = { page?: number; warehouse?: string; status?: StockCountStatus | "" };

const OPEN: StockCountStatus[] = ["DRAFT", "IN_PROGRESS", "COUNTED"];
export const isOpen = (status: StockCountStatus) => OPEN.includes(status);

export function useCountDue() {
  return useQuery({
    queryKey: countKeys.due(),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/stock/count-due/");
      if (error || !data) throw error ?? new Error("Lignes à compter indisponibles");
      return data;
    },
  });
}

export function useStockCounts(params: CountParams) {
  return useQuery({
    queryKey: countKeys.list(params),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/stock-counts/", {
        params: {
          query: {
            page: params.page,
            warehouse: params.warehouse || undefined,
            status: params.status || undefined,
          },
        },
      });
      if (error || !data) throw error ?? new Error("Inventaires indisponibles");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

export function useStockCount(id: string) {
  return useQuery({
    queryKey: countKeys.detail(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/stock-counts/{id}/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Inventaire indisponible");
      return data;
    },
  });
}

/** Aperçu des lignes qu'un inventaire prendrait (sans le créer) ; l'erreur garde son code. */
export function useCountPreview(body: StockCountInput | null) {
  return useQuery({
    queryKey: countKeys.preview(body ?? ({} as StockCountInput)),
    enabled: body !== null,
    queryFn: async () => {
      const { data, error } = await api.POST("/api/v1/stock-counts/preview/", {
        body: body as StockCountInput,
      });
      if (error || !data) throw error ?? new Error("Aperçu indisponible");
      return data;
    },
  });
}

export function useCreateCount() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: StockCountInput) => {
      const { data, error } = await api.POST("/api/v1/stock-counts/", { body });
      if (error || !data) throw error ?? new Error("Inventaire non créé");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: countKeys.all }),
  });
}

function useCountMutation<Input>(send: (input: Input) => Promise<unknown>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: send,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: countKeys.all });
      await queryClient.invalidateQueries({ queryKey: stockKeys.all });
    },
  });
}

export function useRecordCount(id: string) {
  return useCountMutation(
    async ({
      line,
      counted_qty,
      counted_serials,
    }: {
      line: string;
      counted_qty?: string;
      counted_serials?: string[];
    }) => {
      // Article sérialisé (lot 20.1) : la liste des n° présents tient lieu de quantité.
      const body = counted_serials ? { counted_serials } : { counted_qty };
      const { data, error } = await api.POST("/api/v1/stock-counts/{id}/lines/{line_id}/count/", {
        params: { path: { id, line_id: line } },
        body,
      });
      if (error || !data) throw error ?? new Error("Comptage refusé");
      return data;
    },
  );
}

export function useRecount(id: string) {
  return useCountMutation(async (line: string) => {
    const { data, error } = await api.POST("/api/v1/stock-counts/{id}/lines/{line_id}/recount/", {
      params: { path: { id, line_id: line } },
    });
    if (error || !data) throw error ?? new Error("Recomptage refusé");
    return data;
  });
}

export function useCountAction(id: string) {
  return useCountMutation(
    async ({ action, comment }: { action: "finish" | "validate" | "cancel"; comment?: string }) => {
      const path = { params: { path: { id } } };
      const { data, error } =
        action === "finish"
          ? await api.POST("/api/v1/stock-counts/{id}/finish/", path)
          : action === "cancel"
            ? await api.POST("/api/v1/stock-counts/{id}/cancel/", path)
            : await api.POST("/api/v1/stock-counts/{id}/validate/", {
                ...path,
                body: { comment: comment ?? "" },
              });
      if (error || !data) throw error ?? new Error("Action refusée");
      return data;
    },
  );
}
