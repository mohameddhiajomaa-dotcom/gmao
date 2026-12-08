import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type FailureCode = components["schemas"]["FailureCode"];
export type FailureCodeInput = components["schemas"]["FailureCodeRequest"];
export type FailureCodeUpdate = components["schemas"]["PatchedFailureCodeRequest"];

const keys = { all: ["failure-codes"] as const };

export function useFailureCodes() {
  return useQuery({
    queryKey: [...keys.all, "list"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/failure-codes/", {
        params: { query: { page_size: 500 } },
      });
      if (error || !data) throw error ?? new Error("Codes indisponibles");
      return data.results;
    },
  });
}

export function useMachineFamilies() {
  return useQuery({
    queryKey: ["asset-classes", "families"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/asset-classes/", {
        params: { query: { kind: "MACHINE_FAMILY", page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("Familles indisponibles");
      return data.results;
    },
  });
}

export function useSaveFailureCode() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      id,
      body,
    }: {
      id?: string;
      body: FailureCodeInput | FailureCodeUpdate;
    }) => {
      const { data, error } = id
        ? await api.PATCH("/api/v1/failure-codes/{id}/", {
            params: { path: { id } },
            body: body as FailureCodeUpdate,
          })
        : await api.POST("/api/v1/failure-codes/", { body: body as FailureCodeInput });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.all }),
  });
}
