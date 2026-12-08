import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type Department = components["schemas"]["Department"];
export type DepartmentInput = components["schemas"]["DepartmentRequest"];
export type JobTitle = components["schemas"]["JobTitle"];
export type JobTitleInput = components["schemas"]["JobTitleRequest"];
export type Trade = components["schemas"]["Trade"];
export type TradeInput = components["schemas"]["TradeRequest"];
export type EmployeeCategory = components["schemas"]["EmployeeCategoryEnum"];

const keys = {
  departments: ["people", "departments"] as const,
  jobTitles: ["people", "job-titles"] as const,
  trades: ["people", "trades"] as const,
};

/** Petits référentiels de l'organisation : chargés en entier. */
export function useDepartments() {
  return useQuery({
    queryKey: keys.departments,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/departments/", {
        params: { query: { page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("Services indisponibles");
      return data.results;
    },
  });
}

export function useJobTitles() {
  return useQuery({
    queryKey: keys.jobTitles,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/job-titles/", {
        params: { query: { page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("Fonctions indisponibles");
      return data.results;
    },
  });
}

export function useTrades() {
  return useQuery({
    queryKey: keys.trades,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/trades/", {
        params: { query: { page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("Métiers indisponibles");
      return data.results;
    },
  });
}

function useInvalidate(key: readonly string[]) {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: key });
}

export function useSaveDepartment() {
  const invalidate = useInvalidate(keys.departments);
  return useMutation({
    mutationFn: async ({ id, body }: { id?: string; body: DepartmentInput }) => {
      if (id) {
        const { data, error } = await api.PATCH("/api/v1/departments/{id}/", {
          params: { path: { id } },
          body,
        });
        if (error || !data) throw error ?? new Error("Enregistrement impossible");
        return data;
      }
      const { data, error } = await api.POST("/api/v1/departments/", { body });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function useDeleteDepartment() {
  const invalidate = useInvalidate(keys.departments);
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/departments/{id}/", { params: { path: { id } } });
      if (error) throw error;
    },
    onSuccess: invalidate,
  });
}

export function useSaveJobTitle() {
  const invalidate = useInvalidate(keys.jobTitles);
  return useMutation({
    mutationFn: async ({ id, body }: { id?: string; body: JobTitleInput }) => {
      if (id) {
        const { data, error } = await api.PATCH("/api/v1/job-titles/{id}/", {
          params: { path: { id } },
          body,
        });
        if (error || !data) throw error ?? new Error("Enregistrement impossible");
        return data;
      }
      const { data, error } = await api.POST("/api/v1/job-titles/", { body });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function useDeleteJobTitle() {
  const invalidate = useInvalidate(keys.jobTitles);
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/job-titles/{id}/", { params: { path: { id } } });
      if (error) throw error;
    },
    onSuccess: invalidate,
  });
}

export function useSaveTrade() {
  const invalidate = useInvalidate(keys.trades);
  return useMutation({
    mutationFn: async ({ id, body }: { id?: string; body: TradeInput }) => {
      if (id) {
        const { data, error } = await api.PATCH("/api/v1/trades/{id}/", {
          params: { path: { id } },
          body,
        });
        if (error || !data) throw error ?? new Error("Enregistrement impossible");
        return data;
      }
      const { data, error } = await api.POST("/api/v1/trades/", { body });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function useDeleteTrade() {
  const invalidate = useInvalidate(keys.trades);
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/trades/{id}/", { params: { path: { id } } });
      if (error) throw error;
    },
    onSuccess: invalidate,
  });
}
