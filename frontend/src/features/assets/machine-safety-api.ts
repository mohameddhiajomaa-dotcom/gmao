import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type MachineSafety = components["schemas"]["MachineSafety"];
export type MachineSafetyInput = components["schemas"]["MachineSafetyInputRequest"];

const key = (id: string) => ["assets", id, "safety"] as const;

/** Bloc 3.1 : sécurité de la machine (risques, EPI, consignation, habilitations, permis). */
export function useMachineSafety(id: string) {
  return useQuery({
    queryKey: key(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/assets/{id}/safety/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Sécurité indisponible");
      return data;
    },
  });
}

export function useSaveMachineSafety(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: MachineSafetyInput) => {
      const { data, error } = await api.PUT("/api/v1/assets/{id}/safety/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: (data) => queryClient.setQueryData(key(id), data),
  });
}
