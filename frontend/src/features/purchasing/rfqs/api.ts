import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { downloadFile } from "@/lib/api/files";
import type { components } from "@/lib/api/schema";

/** Demandes de prix et offres (lot 21, E76). */
export type Rfq = components["schemas"]["Rfq"];
export type RfqLine = components["schemas"]["RfqLine"];
export type RfqSupplier = components["schemas"]["RfqSupplier"];
export type Quote = components["schemas"]["Quote"];
export type RfqStatus = components["schemas"]["RfqStatusEnum"];
export type InvitationStatus = components["schemas"]["InvitationStatusEnum"];
export type QuoteStatus = components["schemas"]["QuoteStatusEnum"];
export type RfqCreateInput = components["schemas"]["RfqCreateRequest"];
export type LinesInput = components["schemas"]["LinesInputRequest"];
export type QuoteInput = components["schemas"]["QuoteInputRequest"];
export type QuoteLineInput = components["schemas"]["QuoteLineInputRequest"];
export type Comparison = components["schemas"]["Comparison"];
export type ComparisonSupplier = components["schemas"]["ComparisonSupplier"];
export type ComparisonLine = components["schemas"]["ComparisonLine"];
export type ComparisonCell = components["schemas"]["ComparisonCell"];
export type Suggestion = components["schemas"]["Suggestion"];
export type SelectResult = components["schemas"]["SelectResult"];

export type RfqView = "open" | "draft" | "closed" | "all";

export type RfqParams = {
  view?: RfqView;
  overdue?: boolean;
  search?: string;
  page?: number;
};

export const rfqKeys = {
  all: ["rfqs"] as const,
  list: (params: RfqParams) => ["rfqs", "list", params] as const,
  detail: (id: string) => ["rfqs", "detail", id] as const,
  comparison: (id: string) => ["rfqs", "comparison", id] as const,
  suggestions: (id: string) => ["rfqs", "suggestions", id] as const,
};

export function useRfqs(params: RfqParams) {
  return useQuery({
    queryKey: rfqKeys.list(params),
    queryFn: async () => {
      const view = params.view ?? "open";
      const { data, error } = await api.GET("/api/v1/rfqs/", {
        params: {
          query: {
            open: view === "open" ? true : view === "closed" ? false : undefined,
            status: view === "draft" ? "DRAFT" : undefined,
            overdue: params.overdue || undefined,
            search: params.search || undefined,
            page: params.page,
          },
        },
      });
      if (error || !data) throw error ?? new Error("Demandes de prix indisponibles");
      return data;
    },
  });
}

export function useRfq(id: string) {
  return useQuery({
    queryKey: rfqKeys.detail(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/rfqs/{id}/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Demande de prix indisponible");
      return data;
    },
  });
}

export function useRfqComparison(id: string, enabled = true) {
  return useQuery({
    queryKey: rfqKeys.comparison(id),
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/rfqs/{id}/comparison/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Comparatif indisponible");
      return data;
    },
  });
}

export function useRfqSuggestions(id: string | null) {
  return useQuery({
    queryKey: rfqKeys.suggestions(id ?? ""),
    enabled: Boolean(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/rfqs/{id}/suggestions/", {
        params: { path: { id: id as string } },
      });
      if (error || !data) throw error ?? new Error("Suggestions indisponibles");
      return data;
    },
  });
}

/** Toute action sur une demande rafraîchit les demandes, les DA, les BC et les conditions. */
function useRfqMutation<TInput, TResult = Rfq>(run: (input: TInput) => Promise<TResult>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSuccess: () => queryClient.invalidateQueries(),
  });
}

export function useCreateRfq() {
  return useRfqMutation(async (body: RfqCreateInput) => {
    const { data, error } = await api.POST("/api/v1/rfqs/", { body });
    if (error || !data) throw error ?? new Error("Création refusée");
    return data;
  });
}

export function useUpdateRfq(id: string) {
  return useRfqMutation(async (body: { response_due_on?: string | null; notes?: string }) => {
    const { data, error } = await api.PATCH("/api/v1/rfqs/{id}/", {
      params: { path: { id } },
      body,
    });
    if (error || !data) throw error ?? new Error("Modification refusée");
    return data as Rfq;
  });
}

export function useRfqAction(id: string) {
  const path = { params: { path: { id } } };
  return {
    send: useRfqMutation(async () => {
      const { data, error } = await api.POST("/api/v1/rfqs/{id}/send/", path);
      if (error || !data) throw error ?? new Error("Envoi refusé");
      return data;
    }),
    close: useRfqMutation(async () => {
      const { data, error } = await api.POST("/api/v1/rfqs/{id}/close/", path);
      if (error || !data) throw error ?? new Error("Clôture refusée");
      return data;
    }),
    cancel: useRfqMutation(async (reason: string) => {
      const { data, error } = await api.POST("/api/v1/rfqs/{id}/cancel/", {
        ...path,
        body: { reason },
      });
      if (error || !data) throw error ?? new Error("Annulation refusée");
      return data;
    }),
    addLines: useRfqMutation(async (body: LinesInput) => {
      const { data, error } = await api.POST("/api/v1/rfqs/{id}/lines/", { ...path, body });
      if (error || !data) throw error ?? new Error("Ajout refusé");
      return data;
    }),
    removeLine: useRfqMutation(async (lineId: string) => {
      const { data, error } = await api.DELETE("/api/v1/rfqs/{id}/lines/{line_id}/", {
        params: { path: { id, line_id: lineId } },
      });
      if (error || !data) throw error ?? new Error("Retrait refusé");
      return data;
    }),
    addSupplier: useRfqMutation(async (supplier: string) => {
      const { data, error } = await api.POST("/api/v1/rfqs/{id}/suppliers/", {
        ...path,
        body: { supplier },
      });
      if (error || !data) throw error ?? new Error("Ajout refusé");
      return data;
    }),
    removeSupplier: useRfqMutation(async (rowId: string) => {
      const { data, error } = await api.DELETE("/api/v1/rfqs/{id}/suppliers/{row_id}/", {
        params: { path: { id, row_id: rowId } },
      });
      if (error || !data) throw error ?? new Error("Retrait refusé");
      return data;
    }),
    sendToSupplier: useRfqMutation(async (rowId: string) => {
      const { data, error } = await api.POST("/api/v1/rfqs/{id}/suppliers/{row_id}/send/", {
        params: { path: { id, row_id: rowId } },
      });
      if (error || !data) throw error ?? new Error("Envoi refusé");
      return data;
    }),
    decline: useRfqMutation(async ({ rowId, reason }: { rowId: string; reason: string }) => {
      const { data, error } = await api.POST("/api/v1/rfqs/{id}/suppliers/{row_id}/decline/", {
        params: { path: { id, row_id: rowId } },
        body: { reason },
      });
      if (error || !data) throw error ?? new Error("Déclin refusé");
      return data;
    }),
    recordQuote: useRfqMutation(async (body: QuoteInput) => {
      const { data, error } = await api.POST("/api/v1/rfqs/{id}/quotes/", { ...path, body });
      if (error || !data) throw error ?? new Error("Offre refusée");
      return data;
    }),
  };
}

export function useSelectQuote() {
  return useRfqMutation<{ quoteId: string; lineIds: string[] }, SelectResult>(
    async ({ quoteId, lineIds }) => {
      const { data, error } = await api.POST("/api/v1/quotes/{id}/select/", {
        params: { path: { id: quoteId } },
        body: { rfq_line_ids: lineIds },
      });
      if (error || !data) throw error ?? new Error("Choix refusé");
      return data;
    },
  );
}

export function downloadRfqPdf(rfq: Pick<Rfq, "id" | "code">, rowId: string) {
  return downloadFile(`/api/v1/rfqs/${rfq.id}/suppliers/${rowId}/pdf/`, `${rfq.code}.pdf`);
}
