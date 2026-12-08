import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { useWorkOrderChanged } from "./sheet-api";

export type Assignment = components["schemas"]["WorkOrderAssignment"];
export type AssignmentInput = components["schemas"]["WorkOrderAssignmentRequest"];
export type Part = components["schemas"]["WorkOrderPart"];
export type PartInput = components["schemas"]["WorkOrderPartRequest"];
export type PartUpdate = components["schemas"]["PatchedWorkOrderPartRequest"];
export type Tool = components["schemas"]["WorkOrderTool"];
export type ToolInput = components["schemas"]["WorkOrderToolRequest"];
export type Service = components["schemas"]["WorkOrderService"];
export type ServiceInput = components["schemas"]["WorkOrderServiceRequest"];
export type TimeEntry = components["schemas"]["TimeEntry"];
export type TimeEntryInput = components["schemas"]["TimeEntryRequest"];
export type Costs = components["schemas"]["Costs"];

type Resource = "assignments" | "parts" | "tools" | "services" | "time-entries";

const keys = {
  rows: (id: string, resource: Resource) => ["work-orders", resource, id] as const,
  costs: (id: string) => ["work-orders", "costs", id] as const,
};

/** Après une écriture : la ressource, les coûts et la fiche (heures, coûts) se relisent. */
function useResourceChanged(id: string, resource: Resource) {
  const queryClient = useQueryClient();
  const changed = useWorkOrderChanged(id);
  return () => {
    void queryClient.invalidateQueries({ queryKey: keys.rows(id, resource) });
    void queryClient.invalidateQueries({ queryKey: keys.costs(id) });
    changed();
  };
}

export function useAssignments(id: string) {
  return useQuery({
    queryKey: keys.rows(id, "assignments"),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/work-orders/{work_order_pk}/assignments/", {
        params: { path: { work_order_pk: id } },
      });
      if (error || !data) throw error ?? new Error("Main d'œuvre indisponible");
      return data;
    },
  });
}

export function useAddAssignment(id: string) {
  const changed = useResourceChanged(id, "assignments");
  return useMutation({
    mutationFn: async (body: AssignmentInput) => {
      const { data, error } = await api.POST("/api/v1/work-orders/{work_order_pk}/assignments/", {
        params: { path: { work_order_pk: id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Ajout impossible");
      return data;
    },
    onSuccess: changed,
  });
}

export function useDeleteAssignment(id: string) {
  const changed = useResourceChanged(id, "assignments");
  return useMutation({
    mutationFn: async (rowId: string) => {
      const { error } = await api.DELETE("/api/v1/work-orders/{work_order_pk}/assignments/{id}/", {
        params: { path: { work_order_pk: id, id: rowId } },
      });
      if (error) throw error;
    },
    onSuccess: changed,
  });
}

export function useParts(id: string) {
  return useQuery({
    queryKey: keys.rows(id, "parts"),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/work-orders/{work_order_pk}/parts/", {
        params: { path: { work_order_pk: id } },
      });
      if (error || !data) throw error ?? new Error("Pièces indisponibles");
      return data;
    },
  });
}

export function useAddPart(id: string) {
  const changed = useResourceChanged(id, "parts");
  return useMutation({
    mutationFn: async (body: PartInput) => {
      const { data, error } = await api.POST("/api/v1/work-orders/{work_order_pk}/parts/", {
        params: { path: { work_order_pk: id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Ajout impossible");
      return data;
    },
    onSuccess: changed,
  });
}

export function useUpdatePart(id: string) {
  const changed = useResourceChanged(id, "parts");
  return useMutation({
    mutationFn: async ({ rowId, body }: { rowId: string; body: PartUpdate }) => {
      const { data, error } = await api.PATCH("/api/v1/work-orders/{work_order_pk}/parts/{id}/", {
        params: { path: { work_order_pk: id, id: rowId } },
        body,
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: changed,
  });
}

export function useDeletePart(id: string) {
  const changed = useResourceChanged(id, "parts");
  return useMutation({
    mutationFn: async (rowId: string) => {
      const { error } = await api.DELETE("/api/v1/work-orders/{work_order_pk}/parts/{id}/", {
        params: { path: { work_order_pk: id, id: rowId } },
      });
      if (error) throw error;
    },
    onSuccess: changed,
  });
}

export function useTools(id: string) {
  return useQuery({
    queryKey: keys.rows(id, "tools"),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/work-orders/{work_order_pk}/tools/", {
        params: { path: { work_order_pk: id } },
      });
      if (error || !data) throw error ?? new Error("Outillage indisponible");
      return data;
    },
  });
}

export function useAddTool(id: string) {
  const changed = useResourceChanged(id, "tools");
  return useMutation({
    mutationFn: async (body: ToolInput) => {
      const { data, error } = await api.POST("/api/v1/work-orders/{work_order_pk}/tools/", {
        params: { path: { work_order_pk: id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Ajout impossible");
      return data;
    },
    onSuccess: changed,
  });
}

export function useDeleteTool(id: string) {
  const changed = useResourceChanged(id, "tools");
  return useMutation({
    mutationFn: async (rowId: string) => {
      const { error } = await api.DELETE("/api/v1/work-orders/{work_order_pk}/tools/{id}/", {
        params: { path: { work_order_pk: id, id: rowId } },
      });
      if (error) throw error;
    },
    onSuccess: changed,
  });
}

export function useServices(id: string) {
  return useQuery({
    queryKey: keys.rows(id, "services"),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/work-orders/{work_order_pk}/services/", {
        params: { path: { work_order_pk: id } },
      });
      if (error || !data) throw error ?? new Error("Sous-traitance indisponible");
      return data;
    },
  });
}

export function useAddService(id: string) {
  const changed = useResourceChanged(id, "services");
  return useMutation({
    mutationFn: async (body: ServiceInput) => {
      const { data, error } = await api.POST("/api/v1/work-orders/{work_order_pk}/services/", {
        params: { path: { work_order_pk: id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Ajout impossible");
      return data;
    },
    onSuccess: changed,
  });
}

export function useDeleteService(id: string) {
  const changed = useResourceChanged(id, "services");
  return useMutation({
    mutationFn: async (rowId: string) => {
      const { error } = await api.DELETE("/api/v1/work-orders/{work_order_pk}/services/{id}/", {
        params: { path: { work_order_pk: id, id: rowId } },
      });
      if (error) throw error;
    },
    onSuccess: changed,
  });
}

export function useTimeEntries(id: string) {
  return useQuery({
    queryKey: keys.rows(id, "time-entries"),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/work-orders/{work_order_pk}/time-entries/", {
        params: { path: { work_order_pk: id } },
      });
      if (error || !data) throw error ?? new Error("Pointages indisponibles");
      return data;
    },
  });
}

export function useAddTimeEntry(id: string) {
  const changed = useResourceChanged(id, "time-entries");
  return useMutation({
    mutationFn: async (body: TimeEntryInput) => {
      const { data, error } = await api.POST("/api/v1/work-orders/{work_order_pk}/time-entries/", {
        params: { path: { work_order_pk: id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Ajout impossible");
      return data;
    },
    onSuccess: changed,
  });
}

export function useDeleteTimeEntry(id: string) {
  const changed = useResourceChanged(id, "time-entries");
  return useMutation({
    mutationFn: async (rowId: string) => {
      const { error } = await api.DELETE("/api/v1/work-orders/{work_order_pk}/time-entries/{id}/", {
        params: { path: { work_order_pk: id, id: rowId } },
      });
      if (error) throw error;
    },
    onSuccess: changed,
  });
}

export function useTimer(id: string) {
  const changed = useResourceChanged(id, "time-entries");
  return useMutation({
    mutationFn: async (action: "start" | "stop") => {
      const { data, error } =
        action === "start"
          ? await api.POST("/api/v1/work-orders/{id}/timer/start/", {
              params: { path: { id } },
              body: {},
            })
          : await api.POST("/api/v1/work-orders/{id}/timer/stop/", {
              params: { path: { id } },
              body: {},
            });
      if (error || !data) throw error ?? new Error("Chronomètre indisponible");
      return data;
    },
    onSuccess: changed,
  });
}

export function useSaveDowntime(id: string) {
  const queryClient = useQueryClient();
  const changed = useWorkOrderChanged(id);
  return useMutation({
    mutationFn: async (body: {
      production_stopped: boolean;
      downtime_start: string | null;
      downtime_end: string | null;
    }) => {
      const { data, error } = await api.PATCH("/api/v1/work-orders/{id}/downtime/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: keys.costs(id) });
      changed();
    },
  });
}

export function useCosts(id: string) {
  return useQuery({
    queryKey: keys.costs(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/work-orders/{id}/costs/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Coûts indisponibles");
      return data;
    },
  });
}

export type IssuePartInput = components["schemas"]["IssuePartRequest"];
export type IssuePartResult = components["schemas"]["IssuePartResult"];

/** Sortie d'une pièce stockée pour l'OT (règle 8) : stock, coût au CUMP. */
export function useIssuePart(id: string) {
  const changed = useResourceChanged(id, "parts");
  return useMutation({
    mutationFn: async ({ rowId, body }: { rowId: string; body: IssuePartInput }) => {
      const { data, error } = await api.POST(
        "/api/v1/work-orders/{work_order_pk}/parts/{id}/issue/",
        { params: { path: { work_order_pk: id, id: rowId } }, body },
      );
      if (error || !data) throw error ?? new Error("Sortie refusée");
      return data;
    },
    onSuccess: changed,
  });
}

/** Retour au magasin d'une pièce sortie, au coût de sa sortie. */
export function useReturnPart(id: string) {
  const changed = useResourceChanged(id, "parts");
  return useMutation({
    mutationFn: async ({
      rowId,
      body,
    }: {
      rowId: string;
      body: components["schemas"]["ReturnPartRequest"];
    }) => {
      const { data, error } = await api.POST(
        "/api/v1/work-orders/{work_order_pk}/parts/{id}/return/",
        { params: { path: { work_order_pk: id, id: rowId } }, body },
      );
      if (error || !data) throw error ?? new Error("Retour refusé");
      return data;
    },
    onSuccess: changed,
  });
}
