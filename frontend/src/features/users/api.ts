import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type User = components["schemas"]["User"];
export type UserInput = components["schemas"]["UserRequest"];
export type Membership = User["memberships"][number];
export type RoleOption = components["schemas"]["Role"];
export type UserListParams = { page: number; search: string };
export type UserAction = "deactivate" | "reactivate" | "send-password-reset";

export const usersKeys = {
  all: ["users"] as const,
  list: (params: UserListParams) => ["users", "list", params] as const,
};

export function useUsers(params: UserListParams) {
  return useQuery({
    queryKey: usersKeys.list(params),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/users/", {
        params: { query: { page: params.page, search: params.search || undefined } },
      });
      if (error || !data) throw error ?? new Error("Utilisateurs indisponibles");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

export function useSaveUser() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, values }: { id?: string; values: UserInput }) => {
      const { data, error } = id
        ? await api.PATCH("/api/v1/users/{id}/", { params: { path: { id } }, body: values })
        : await api.POST("/api/v1/users/", { body: values });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: usersKeys.all }),
  });
}

export function useUserAction() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, action }: { id: string; action: UserAction }) => {
      const options = { params: { path: { id } } };
      const { error } =
        action === "deactivate"
          ? await api.POST("/api/v1/users/{id}/deactivate/", options)
          : action === "reactivate"
            ? await api.POST("/api/v1/users/{id}/reactivate/", options)
            : await api.POST("/api/v1/users/{id}/send-password-reset/", options);
      if (error) throw error;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: usersKeys.all }),
  });
}

export function useRoleOptions() {
  return useQuery({
    queryKey: ["roles", "options"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/roles/", {
        params: { query: { page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("Rôles indisponibles");
      return data.results;
    },
  });
}

export function useGrantRole() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: { user: string; site: string | null; role: string }) => {
      const { data, error } = await api.POST("/api/v1/site-memberships/", { body });
      if (error || !data) throw error ?? new Error("Attribution impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: usersKeys.all }),
  });
}

export function useRevokeRole() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/site-memberships/{id}/", {
        params: { path: { id } },
      });
      if (error) throw error;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: usersKeys.all }),
  });
}
