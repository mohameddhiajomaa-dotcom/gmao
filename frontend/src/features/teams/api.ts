import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type Team = components["schemas"]["Team"];
export type TeamInput = components["schemas"]["TeamRequest"];

const key = ["people", "teams"] as const;

export function useTeams(site?: string | null) {
  return useQuery({
    queryKey: [...key, site ?? "all"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/teams/", {
        params: { query: { site: site ?? undefined, page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("Équipes indisponibles");
      return data.results;
    },
  });
}

export function useSaveTeam() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, body }: { id?: string; body: TeamInput }) => {
      if (id) {
        const { data, error } = await api.PATCH("/api/v1/teams/{id}/", {
          params: { path: { id } },
          body,
        });
        if (error || !data) throw error ?? new Error("Enregistrement impossible");
        return data;
      }
      const { data, error } = await api.POST("/api/v1/teams/", { body });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: key }),
  });
}

export function useDeleteTeam() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/teams/{id}/", { params: { path: { id } } });
      if (error) throw error;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: key }),
  });
}
