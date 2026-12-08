import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type Role = components["schemas"]["Role"];
export type PermissionCatalog = components["schemas"]["PermissionCatalogModule"][];

export const rolesKeys = {
  all: ["roles"] as const,
  list: (page: number) => ["roles", "list", page] as const,
  detail: (id: string) => ["roles", "detail", id] as const,
};

export function useRoles(page: number) {
  return useQuery({
    queryKey: rolesKeys.list(page),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/roles/", { params: { query: { page } } });
      if (error || !data) throw error ?? new Error("Rôles indisponibles");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

export function useRole(id: string) {
  return useQuery({
    queryKey: rolesKeys.detail(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/roles/{id}/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Rôle indisponible");
      return data;
    },
  });
}

export function usePermissionCatalog() {
  return useQuery({
    queryKey: ["permissions", "catalog"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/permissions/");
      if (error || !data) throw error ?? new Error("Catalogue indisponible");
      return data;
    },
    staleTime: Infinity,
  });
}

export function useCreateRole() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: { code: string; name: string }) => {
      const { data, error } = await api.POST("/api/v1/roles/", {
        body: { ...body, permissions: [] },
      });
      if (error || !data) throw error ?? new Error("Création impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: rolesKeys.all }),
  });
}

export function useDuplicateRole() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, body }: { id: string; body: { code: string; name: string } }) => {
      const { data, error } = await api.POST("/api/v1/roles/{id}/duplicate/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Duplication impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: rolesKeys.all }),
  });
}

export function useSaveRolePermissions() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, permissions }: { id: string; permissions: string[] }) => {
      const { data, error } = await api.PATCH("/api/v1/roles/{id}/", {
        params: { path: { id } },
        body: { permissions },
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: rolesKeys.all }),
  });
}

export function useDeleteRole() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/roles/{id}/", { params: { path: { id } } });
      if (error) throw error;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: rolesKeys.all }),
  });
}
