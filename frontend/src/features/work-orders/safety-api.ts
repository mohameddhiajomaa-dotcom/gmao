import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { useWorkOrderChanged } from "./sheet-api";

export type WorkPermit = components["schemas"]["WorkPermit"];
export type PermitInput = components["schemas"]["WorkPermitRequest"];
export type LotoStep = components["schemas"]["LotoStep"];
export type LotoStepInput = components["schemas"]["LotoStepRequest"];

const keys = {
  permits: (id: string) => ["work-orders", "permits", id] as const,
  steps: (id: string) => ["work-orders", "loto-steps", id] as const,
};

function useSafetyChanged(id: string, key: readonly unknown[]) {
  const queryClient = useQueryClient();
  const changed = useWorkOrderChanged(id);
  return () => {
    void queryClient.invalidateQueries({ queryKey: key });
    changed();
  };
}

export function usePermits(id: string) {
  return useQuery({
    queryKey: keys.permits(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/work-orders/{work_order_pk}/permits/", {
        params: { path: { work_order_pk: id } },
      });
      if (error || !data) throw error ?? new Error("Permis indisponibles");
      return data;
    },
  });
}

export function useAddPermit(id: string) {
  const changed = useSafetyChanged(id, keys.permits(id));
  return useMutation({
    mutationFn: async (body: PermitInput) => {
      const { data, error } = await api.POST("/api/v1/work-orders/{work_order_pk}/permits/", {
        params: { path: { work_order_pk: id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Ajout impossible");
      return data;
    },
    onSuccess: changed,
  });
}

export function usePermitAction(id: string) {
  const changed = useSafetyChanged(id, keys.permits(id));
  return useMutation({
    mutationFn: async ({ permitId, action }: { permitId: string; action: "issue" | "close" }) => {
      const path = { work_order_pk: id, id: permitId };
      const { data, error } =
        action === "issue"
          ? await api.POST("/api/v1/work-orders/{work_order_pk}/permits/{id}/issue/", {
              params: { path },
            })
          : await api.POST("/api/v1/work-orders/{work_order_pk}/permits/{id}/close/", {
              params: { path },
            });
      if (error || !data) throw error ?? new Error("Action impossible");
      return data;
    },
    onSuccess: changed,
  });
}

export function useLotoSteps(id: string) {
  return useQuery({
    queryKey: keys.steps(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/work-orders/{work_order_pk}/loto-steps/", {
        params: { path: { work_order_pk: id } },
      });
      if (error || !data) throw error ?? new Error("Consignation indisponible");
      return data;
    },
  });
}

export function useAddLotoStep(id: string) {
  const changed = useSafetyChanged(id, keys.steps(id));
  return useMutation({
    mutationFn: async (body: LotoStepInput) => {
      const { data, error } = await api.POST("/api/v1/work-orders/{work_order_pk}/loto-steps/", {
        params: { path: { work_order_pk: id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Ajout impossible");
      return data;
    },
    onSuccess: changed,
  });
}

export function useLotoAction(id: string) {
  const changed = useSafetyChanged(id, keys.steps(id));
  return useMutation({
    mutationFn: async ({
      stepId,
      action,
    }: {
      stepId: string;
      action: "complete" | "verify" | "delete";
    }) => {
      const path = { work_order_pk: id, id: stepId };
      if (action === "delete") {
        const { error } = await api.DELETE("/api/v1/work-orders/{work_order_pk}/loto-steps/{id}/", {
          params: { path },
        });
        if (error) throw error;
        return;
      }
      const { error } =
        action === "complete"
          ? await api.POST("/api/v1/work-orders/{work_order_pk}/loto-steps/{id}/complete/", {
              params: { path },
            })
          : await api.POST("/api/v1/work-orders/{work_order_pk}/loto-steps/{id}/verify/", {
              params: { path },
            });
      if (error) throw error;
    },
    onSuccess: changed,
  });
}
