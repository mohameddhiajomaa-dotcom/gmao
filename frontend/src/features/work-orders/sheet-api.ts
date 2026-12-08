import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { workOrdersKeys, type WorkOrderUpdate } from "./api";

export type TransitionRow = components["schemas"]["TransitionRow"];
export type StatusHistoryRow = components["schemas"]["StatusHistory"];
export type WorkOrderTask = components["schemas"]["WorkOrderTask"];
export type TaskInput = components["schemas"]["WorkOrderTaskRequest"];
export type TaskUpdate = components["schemas"]["PatchedWorkOrderTaskRequest"];

const keys = {
  transitions: (id: string) => ["work-orders", "transitions", id] as const,
  statusHistory: (id: string) => ["work-orders", "status-history", id] as const,
  scheduleChanges: (id: string) => ["work-orders", "schedule-changes", id] as const,
  tasks: (id: string) => ["work-orders", "tasks", id] as const,
};

/** Après une écriture sur l'OT : la fiche, ses transitions et la liste se relisent. */
export function useWorkOrderChanged(id: string) {
  const queryClient = useQueryClient();
  return () => {
    void queryClient.invalidateQueries({ queryKey: workOrdersKeys.detail(id) });
    void queryClient.invalidateQueries({ queryKey: keys.transitions(id) });
    void queryClient.invalidateQueries({ queryKey: keys.statusHistory(id) });
    void queryClient.invalidateQueries({ queryKey: ["work-orders", "list"] });
  };
}

export function useTransitions(id: string) {
  return useQuery({
    queryKey: keys.transitions(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/work-orders/{id}/transitions/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Transitions indisponibles");
      return data;
    },
  });
}

export function useApplyTransition(id: string) {
  const changed = useWorkOrderChanged(id);
  return useMutation({
    mutationFn: async (body: { to_status: string; comment: string }) => {
      const { data, error } = await api.POST("/api/v1/work-orders/{id}/transition/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Changement impossible");
      return data;
    },
    onSuccess: changed,
  });
}

export function useStatusHistory(id: string) {
  return useQuery({
    queryKey: keys.statusHistory(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/work-orders/{id}/status-history/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Historique indisponible");
      return data;
    },
  });
}

/** Déplacements du planning confirmés (bloc 6.2). */
export function useScheduleChanges(id: string) {
  return useQuery({
    queryKey: keys.scheduleChanges(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/work-orders/{id}/schedule-changes/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Déplacements indisponibles");
      return data;
    },
  });
}

export function useUpdateWorkOrder(id: string) {
  const changed = useWorkOrderChanged(id);
  return useMutation({
    mutationFn: async (body: WorkOrderUpdate) => {
      const { data, error } = await api.PATCH("/api/v1/work-orders/{id}/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: changed,
  });
}

export function useTasks(id: string) {
  return useQuery({
    queryKey: keys.tasks(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/work-orders/{work_order_pk}/tasks/", {
        params: { path: { work_order_pk: id } },
      });
      if (error || !data) throw error ?? new Error("Tâches indisponibles");
      return data;
    },
  });
}

function useTasksChanged(id: string) {
  const queryClient = useQueryClient();
  const changed = useWorkOrderChanged(id);
  return () => {
    void queryClient.invalidateQueries({ queryKey: keys.tasks(id) });
    changed();
  };
}

export function useAddTask(id: string) {
  const changed = useTasksChanged(id);
  return useMutation({
    mutationFn: async (body: TaskInput) => {
      const { data, error } = await api.POST("/api/v1/work-orders/{work_order_pk}/tasks/", {
        params: { path: { work_order_pk: id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Ajout impossible");
      return data;
    },
    onSuccess: changed,
  });
}

/** Remplace une tâche dans la checklist en cache (réponse du serveur), sans tout relire. */
function useTaskSaved(id: string) {
  const queryClient = useQueryClient();
  const changed = useWorkOrderChanged(id);
  return (task: WorkOrderTask) => {
    queryClient.setQueryData<WorkOrderTask[]>(keys.tasks(id), (tasks) =>
      tasks?.map((row) => (row.id === task.id ? task : row)),
    );
    changed();
  };
}

export function useUpdateTask(id: string) {
  const saved = useTaskSaved(id);
  return useMutation({
    mutationFn: async ({ taskId, body }: { taskId: string; body: TaskUpdate }) => {
      const { data, error } = await api.PATCH("/api/v1/work-orders/{work_order_pk}/tasks/{id}/", {
        params: { path: { work_order_pk: id, id: taskId } },
        body,
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: saved,
  });
}

export function useDeleteTask(id: string) {
  const changed = useTasksChanged(id);
  return useMutation({
    mutationFn: async (taskId: string) => {
      const { error } = await api.DELETE("/api/v1/work-orders/{work_order_pk}/tasks/{id}/", {
        params: { path: { work_order_pk: id, id: taskId } },
      });
      if (error) throw error;
    },
    onSuccess: changed,
  });
}

export function useReorderTasks(id: string) {
  const changed = useTasksChanged(id);
  return useMutation({
    mutationFn: async (ids: string[]) => {
      const { data, error } = await api.POST("/api/v1/work-orders/{work_order_pk}/tasks/reorder/", {
        params: { path: { work_order_pk: id } },
        body: { ids },
      });
      if (error || !data) throw error ?? new Error("Réordonnancement impossible");
      return data;
    },
    onSuccess: changed,
  });
}

export function useClearTask(id: string) {
  const saved = useTaskSaved(id);
  return useMutation({
    mutationFn: async (taskId: string) => {
      const { data, error } = await api.POST(
        "/api/v1/work-orders/{work_order_pk}/tasks/{id}/clear/",
        { params: { path: { work_order_pk: id, id: taskId } } },
      );
      if (error || !data) throw error ?? new Error("Effacement impossible");
      return data;
    },
    onSuccess: saved,
  });
}
