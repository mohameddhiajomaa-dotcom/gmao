import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

/** Formations, plan annuel et règle 20 (lot 24.1, E79). */
export type Training = components["schemas"]["Training"];
export type TrainingInput = components["schemas"]["TrainingRequest"];
export type Participation = components["schemas"]["Participation"];
export type TrainingPlan = components["schemas"]["TrainingPlan"];
export type ValidateInput = components["schemas"]["ValidateRequest"];

const KEY = ["trainings"] as const;

export function useTrainingPlan(year: number, site?: string | null) {
  return useQuery({
    queryKey: [...KEY, "plan", year, site ?? "all"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/training-plan/", {
        params: { query: { year, site: site ?? undefined } },
      });
      if (error || !data) throw error ?? new Error("Plan indisponible");
      return data;
    },
  });
}

export function useTrainings(params: { year: number; site?: string | null }) {
  return useQuery({
    queryKey: [...KEY, "list", params],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/trainings/", {
        params: {
          query: { year: params.year, site: params.site ?? undefined, page_size: 200 },
        },
      });
      if (error || !data) throw error ?? new Error("Formations indisponibles");
      return data.results;
    },
  });
}

export function useParticipants(training: string) {
  return useQuery({
    queryKey: [...KEY, "participants", training],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/trainings/{id}/participants/", {
        params: { path: { id: training } },
      });
      if (error || !data) throw error ?? new Error("Participants indisponibles");
      return data;
    },
  });
}

export function useEmployeeTrainings(employee: string, enabled = true) {
  return useQuery({
    queryKey: [...KEY, "employee", employee],
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/training-participations/", {
        params: { query: { employee, page_size: 100 } },
      });
      if (error || !data) throw error ?? new Error("Formations indisponibles");
      return data.results;
    },
  });
}

function useTrainingMutation<TInput, TResult>(run: (input: TInput) => Promise<TResult>) {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn: run, onSuccess: () => queryClient.invalidateQueries() });
}

export function useCreateTraining() {
  return useTrainingMutation(async (body: TrainingInput) => {
    const { data, error } = await api.POST("/api/v1/trainings/", { body });
    if (error || !data) throw error ?? new Error("Formation refusée");
    return data;
  });
}

export function useSaveBudget() {
  return useTrainingMutation(async (body: { site: string; year: number; amount: string }) => {
    const { data, error } = await api.POST("/api/v1/training-budgets/", { body });
    if (error || !data) throw error ?? new Error("Budget refusé");
    return data;
  });
}

export function useTrainingActions(id: string) {
  const path = { params: { path: { id } } };
  return {
    complete: useTrainingMutation(async () => {
      const { data, error } = await api.POST("/api/v1/trainings/{id}/complete/", path);
      if (error || !data) throw error ?? new Error("Refusé");
      return data;
    }),
    cancel: useTrainingMutation(async () => {
      const { data, error } = await api.POST("/api/v1/trainings/{id}/cancel/", path);
      if (error || !data) throw error ?? new Error("Refusé");
      return data;
    }),
    enrol: useTrainingMutation(async (employees: string[]) => {
      const { data, error } = await api.POST("/api/v1/trainings/{id}/participants/", {
        ...path,
        body: { employees },
      });
      if (error || !data) throw error ?? new Error("Inscription refusée");
      return data;
    }),
    validate: useTrainingMutation(async ({ pid, ...body }: ValidateInput & { pid: string }) => {
      const { data, error } = await api.POST(
        "/api/v1/trainings/{id}/participants/{pid}/validate/",
        { params: { path: { id, pid } }, body },
      );
      if (error || !data) throw error ?? new Error("Validation refusée");
      return data;
    }),
  };
}
