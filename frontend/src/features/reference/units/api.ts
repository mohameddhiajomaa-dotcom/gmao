import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type Unit = components["schemas"]["UnitOfMeasure"];
export type UnitInput = components["schemas"]["UnitOfMeasureRequest"];

const keys = { all: ["units"] as const };

export function useUnits(page: number) {
  return useQuery({
    queryKey: ["units", "list", page],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/units/", { params: { query: { page } } });
      if (error || !data) throw error ?? new Error("Unités indisponibles");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

export function useSaveUnit() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, values }: { id?: string; values: UnitInput }) => {
      const { data, error } = id
        ? await api.PATCH("/api/v1/units/{id}/", { params: { path: { id } }, body: values })
        : await api.POST("/api/v1/units/", { body: values });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.all }),
  });
}

export function useDeleteUnit() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/units/{id}/", { params: { path: { id } } });
      if (error) throw error;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.all }),
  });
}
