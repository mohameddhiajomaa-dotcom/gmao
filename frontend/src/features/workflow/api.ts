import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type WorkOrderStatus = components["schemas"]["WorkOrderStatus"];
export type StatusUpdate = components["schemas"]["PatchedWorkOrderStatusRequest"];
export type WorkOrderTransition = components["schemas"]["WorkOrderTransition"];
export type TransitionUpdate = components["schemas"]["PatchedWorkOrderTransitionRequest"];

const keys = {
  statuses: ["work-order-statuses"] as const,
  transitions: ["work-order-transitions"] as const,
};

export function useTransitions() {
  return useQuery({
    queryKey: keys.transitions,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/work-order-transitions/", {
        params: { query: { page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("Transitions indisponibles");
      return data.results;
    },
  });
}

export function useSaveStatus() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, body }: { id: string; body: StatusUpdate }) => {
      const { data, error } = await api.PATCH("/api/v1/work-order-statuses/{id}/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: keys.statuses });
      void queryClient.invalidateQueries({ queryKey: ["work-orders"] });
    },
  });
}

export function useSaveTransition() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, body }: { id: string; body: TransitionUpdate }) => {
      const { data, error } = await api.PATCH("/api/v1/work-order-transitions/{id}/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.transitions }),
  });
}
