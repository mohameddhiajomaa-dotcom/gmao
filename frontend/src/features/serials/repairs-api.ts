import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type ComponentRepair = components["schemas"]["ComponentRepair"];
export type RepairResult = components["schemas"]["RepairResultEnum"];
export type RepairStatus = components["schemas"]["RepairStatusEnum"];
export type SendToRepairInput = components["schemas"]["SendToRepairRequest"];
export type ReturnFromRepairInput = components["schemas"]["ReturnFromRepairRequest"];

export type RepairParams = {
  status?: RepairStatus[];
  serialUnit?: string;
  item?: string;
  site?: string;
  overdue?: boolean;
  search?: string;
  page?: number;
};

export const repairKeys = {
  all: ["component-repairs"] as const,
  list: (params: RepairParams) => ["component-repairs", "list", params] as const,
};

export function useRepairs(params: RepairParams, enabled = true) {
  return useQuery({
    queryKey: repairKeys.list(params),
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/component-repairs/", {
        params: {
          query: {
            status: params.status,
            serial_unit: params.serialUnit,
            item: params.item,
            site: params.site,
            overdue: params.overdue,
            search: params.search || undefined,
            page: params.page,
            page_size: 100,
          },
        },
      });
      if (error || !data) throw error ?? new Error("Réparations indisponibles");
      return data;
    },
  });
}

function useRepairMutation<TInput>(run: (input: TInput) => Promise<ComponentRepair>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSuccess: () => queryClient.invalidateQueries(),
  });
}

export function useSendToRepair() {
  return useRepairMutation(async (body: SendToRepairInput) => {
    const { data, error } = await api.POST("/api/v1/component-repairs/", { body });
    if (error || !data) throw error ?? new Error("Envoi refusé");
    return data;
  });
}

export function useReturnFromRepair(id: string) {
  return useRepairMutation(async (body: ReturnFromRepairInput) => {
    const { data, error } = await api.POST("/api/v1/component-repairs/{id}/return/", {
      params: { path: { id } },
      body,
    });
    if (error || !data) throw error ?? new Error("Retour refusé");
    return data;
  });
}

export function useCancelRepair(id: string) {
  return useRepairMutation(async (comment: string) => {
    const { data, error } = await api.POST("/api/v1/component-repairs/{id}/cancel/", {
      params: { path: { id } },
      body: { comment },
    });
    if (error || !data) throw error ?? new Error("Annulation refusée");
    return data;
  });
}
