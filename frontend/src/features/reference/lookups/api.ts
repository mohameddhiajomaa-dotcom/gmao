import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type LookupValue = components["schemas"]["LookupValue"];
export type LookupInput = components["schemas"]["LookupValueRequest"];
export type LookupDomain = components["schemas"]["LookupDomain"];

const keys = { all: ["lookups"] as const };

export function useLookupDomains() {
  return useQuery({
    queryKey: ["lookups", "domains"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/lookups/domains/");
      if (error || !data) throw error ?? new Error("Listes indisponibles");
      return data;
    },
    staleTime: Infinity,
  });
}

export function useLookups(domain: string | undefined, page: number) {
  return useQuery({
    queryKey: ["lookups", "list", domain, page],
    enabled: Boolean(domain),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/lookups/", {
        params: { query: { domain: domain as LookupInput["domain"], page } },
      });
      if (error || !data) throw error ?? new Error("Valeurs indisponibles");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

export function useSaveLookup() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, values }: { id?: string; values: LookupInput }) => {
      const { data, error } = id
        ? await api.PATCH("/api/v1/lookups/{id}/", { params: { path: { id } }, body: values })
        : await api.POST("/api/v1/lookups/", { body: values });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.all }),
  });
}

export function useDeleteLookup() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/lookups/{id}/", { params: { path: { id } } });
      if (error) throw error;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.all }),
  });
}
