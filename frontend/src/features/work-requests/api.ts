import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { uploadForm } from "@/lib/api/files";
import type { components } from "@/lib/api/schema";

export type WorkRequest = components["schemas"]["WorkRequest"];
export type WorkRequestInput = components["schemas"]["WorkRequestRequest"];
export type ConvertInput = components["schemas"]["ConvertRequest"];
export type Urgency = components["schemas"]["UrgencyEnum"];
export type RequestStatus = components["schemas"]["RequestStatusEnum"];

export type RequestListParams = {
  page?: number;
  /** Filtre sur mesure (bloc 6.3) : arbre JSON. */
  where?: string;
  mine?: boolean;
  open?: boolean;
  site?: string;
  asset?: string;
  ordering?: string;
};

export const requestsKeys = {
  all: ["work-requests"] as const,
  list: (params: RequestListParams) => ["work-requests", "list", params] as const,
  similar: (id: string) => ["work-requests", "similar", id] as const,
  triageCount: ["work-requests", "triage-count"] as const,
};

export function useWorkRequests(params: RequestListParams, enabled = true) {
  return useQuery({
    queryKey: requestsKeys.list(params),
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/work-requests/", {
        params: {
          query: {
            page: params.page,
            where: params.where,
            mine: params.mine,
            open: params.open,
            site: params.site,
            asset: params.asset,
            ordering: params.ordering,
          },
        },
      });
      if (error || !data) throw error ?? new Error("Demandes indisponibles");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

/** Nombre de DI à trier (barre latérale). */
export function useTriageCount(enabled: boolean) {
  return useQuery({
    queryKey: requestsKeys.triageCount,
    enabled,
    queryFn: async () => {
      const { data } = await api.GET("/api/v1/work-requests/", {
        params: { query: { open: true, page_size: 1 } },
      });
      return data?.count ?? 0;
    },
    refetchInterval: 60_000,
  });
}

export function useSimilarRequests(id: string | undefined) {
  return useQuery({
    queryKey: requestsKeys.similar(id ?? ""),
    enabled: Boolean(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/work-requests/{id}/similar/", {
        params: { path: { id: id ?? "" } },
      });
      if (error || !data) throw error ?? new Error("Demandes indisponibles");
      return data;
    },
  });
}

function useRequestMutation<T>(run: (payload: T) => Promise<WorkRequest>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: requestsKeys.all }),
  });
}

export function useCreateRequest() {
  return useRequestMutation(async (body: WorkRequestInput) => {
    const { data, error } = await api.POST("/api/v1/work-requests/", { body });
    if (error || !data) throw error ?? new Error("Envoi impossible");
    return data;
  });
}

export function uploadRequestPhoto(id: string, file: File) {
  return uploadForm("/api/v1/documents/", {
    target: `work.workrequest:${id}`,
    kind: "PHOTO",
    title: file.name,
    file,
  });
}

export function useCancelRequest() {
  return useRequestMutation(async (id: string) => {
    const { data, error } = await api.POST("/api/v1/work-requests/{id}/cancel/", {
      params: { path: { id } },
    });
    if (error || !data) throw error ?? new Error("Annulation impossible");
    return data;
  });
}

export function useRejectRequest() {
  return useRequestMutation(async ({ id, reason }: { id: string; reason: string }) => {
    const { data, error } = await api.POST("/api/v1/work-requests/{id}/reject/", {
      params: { path: { id } },
      body: { reason },
    });
    if (error || !data) throw error ?? new Error("Rejet impossible");
    return data;
  });
}

export function useMergeRequest() {
  return useRequestMutation(async ({ id, into }: { id: string; into: string }) => {
    const { data, error } = await api.POST("/api/v1/work-requests/{id}/merge/", {
      params: { path: { id } },
      body: { into },
    });
    if (error || !data) throw error ?? new Error("Fusion impossible");
    return data;
  });
}

export function useConvertRequest() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, body }: { id: string; body: ConvertInput }) => {
      const { data, error } = await api.POST("/api/v1/work-requests/{id}/convert/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Conversion impossible");
      return data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: requestsKeys.all });
      void queryClient.invalidateQueries({ queryKey: ["work-orders"] });
    },
  });
}

/** Priorité proposée à la conversion (E32) : urgente avec arrêt 1, urgente 2, normale 3, basse 4. */
export function proposedPriority(request: Pick<WorkRequest, "urgency" | "production_stopped">) {
  if (request.urgency === "URGENT") return request.production_stopped ? 1 : 2;
  return request.urgency === "LOW" ? 4 : 3;
}
